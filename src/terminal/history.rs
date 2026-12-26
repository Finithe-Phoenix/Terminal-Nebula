//! Per-PTY, memory-only plain rows behind vt100's styled scrollback.
//! No raw escape sequences are parsed a second time.
use std::collections::VecDeque;

pub(super) const RECENT: usize = 2000;
const OLDER: usize = 100_000 - RECENT;
const PAGE: usize = 256;
const LIMIT: usize = 4 * 1024 * 1024;

#[derive(Default)]
struct Page {
    text: String,
    ends: Vec<u32>,
}

#[derive(Default)]
pub(super) struct History {
    enabled: bool,
    pages: VecDeque<Page>,
    rows: usize,
    bytes: usize,
    scratch: String,
    // Extra rows above vt100's oldest viewport.
    deep: usize,
    selected: Option<(String, isize)>,
}

impl vt100::Callbacks for History {
    fn on_scroll(&mut self, contents: vt100::capture::RowContents<'_>, alternate: bool) {
        if !self.enabled || alternate {
            return;
        }
        self.scratch.clear();
        contents
            .write_formatted_basic(&mut self.scratch, &mut Default::default())
            .unwrap();
        if self.pages.back().is_none_or(|p| p.ends.len() == PAGE) {
            self.pages.push_back(Page::default());
        }
        let page = self.pages.back_mut().unwrap();
        let start = page.text.len();
        page.text
            .extend(vt100::capture::basic_formatted_to_plain(&self.scratch));
        self.bytes += page.text.len() - start;
        page.ends.push(page.text.len() as u32);
        self.rows += 1;
        while self.rows >= OLDER + PAGE || self.bytes > LIMIT {
            let old = self.pages.pop_front().unwrap();
            self.rows -= old.ends.len();
            self.bytes -= old.text.len();
        }
        if self.deep > 0 {
            self.deep = (self.deep + 1).min(self.len());
        }
    }
}

pub(super) type Parser = vt100::Parser<History>;

impl History {
    pub(super) fn new(enabled: bool) -> Self {
        Self {
            enabled,
            ..Default::default()
        }
    }

    fn len(&self) -> usize {
        self.rows.min(OLDER)
    }

    fn row(&self, index: usize) -> &str {
        let physical = index + self.rows - self.len();
        let page = &self.pages[physical / PAGE];
        let i = physical % PAGE;
        let start = if i == 0 { 0 } else { page.ends[i - 1] };
        &page.text[start as usize..page.ends[i] as usize]
    }

    pub(super) fn prefix(&self, height: u16) -> impl Iterator<Item = &str> {
        let first = self.len() - self.deep;
        (first..self.len()).take(height.into()).map(|i| self.row(i))
    }

    pub(super) fn offset(&self, screen: &vt100::Screen) -> usize {
        screen.scrollback() + self.deep
    }

    pub(super) fn highlight(&self) -> Option<u16> {
        self.selected
            .as_ref()
            .map(|(_, distance)| (-distance).max(0) as u16)
    }

    pub(super) fn compact(parser: &mut Parser) -> usize {
        let (screen, history) = parser.screen_and_callbacks_mut();
        let mut freed = screen.compact_scrollback() + history.scratch.capacity();
        history.scratch = String::new();
        for page in &mut history.pages {
            let text = page.text.capacity();
            let ends = page.ends.capacity();
            page.text.shrink_to_fit();
            page.ends.shrink_to_fit();
            freed += text - page.text.capacity();
            freed += (ends - page.ends.capacity()) * size_of::<u32>();
        }
        let pages = history.pages.capacity();
        history.pages.shrink_to_fit();
        freed + (pages - history.pages.capacity()) * size_of::<Page>()
    }

    pub(super) fn process(parser: &mut Parser, bytes: &[u8]) {
        parser.callbacks_mut().selected = None;
        // Inspect the parser state at possible ED 3 / RIS terminators, even
        // if the escape spans reads or more output follows in the same read.
        for part in bytes.split_inclusive(|b| matches!(b, b'J' | b'c')) {
            parser.process(part);
            let (screen, history) = parser.screen_and_callbacks_mut();
            if screen.scrollback() == 0 {
                history.deep = 0;
            }
            if history.rows > 0 && !screen.alternate_screen() && screen.scrollback_len() == 0 {
                *history = Self::new(history.enabled);
            }
        }
    }

    fn seek(&mut self, screen: &mut vt100::Screen, pos: usize) {
        screen.set_scrollback(pos);
        self.deep = if screen.alternate_screen() {
            0
        } else {
            pos.saturating_sub(screen.scrollback_len()).min(self.len())
        };
    }

    pub(super) fn resize(
        parser: &mut Parser,
        rows: std::num::NonZeroU16,
        cols: std::num::NonZeroU16,
    ) {
        // IME dismissal can resize the terminal just after a search. Keep
        // the same top row relative to the cursor if it still exists.
        let old = parser.callbacks().offset(parser.screen());
        let cursor = parser.screen().cursor_position().0;
        parser.set_size(rows, cols);
        let (screen, history) = parser.screen_and_callbacks_mut();
        let delta = cursor as isize - screen.cursor_position().0 as isize;
        let mut pos = if old == 0 {
            0
        } else {
            old.saturating_add_signed(delta)
        };
        if let Some((text, distance)) = history.selected.take() {
            let next = distance + delta;
            if next > -(rows.get() as isize)
                && next <= (history.len() + screen.scrollback_len()) as isize
            {
                pos = next.max(0) as usize;
                history.selected = Some((text, next));
            }
        }
        history.seek(screen, pos);
    }

    pub(super) fn scroll(parser: &mut Parser, delta: Option<i32>) -> bool {
        let (screen, history) = parser.screen_and_callbacks_mut();
        let old = history.offset(screen);
        if old == 0 && delta.is_none() && history.selected.is_none() {
            return false;
        }
        let target = delta.map_or(0, |d| old.saturating_add_signed(d as isize));
        history.seek(screen, target);
        history.selected.take().is_some() || old != history.offset(screen)
    }

    // Only a hit may move the viewport. A miss must not expand 2,000
    // compact vt100 rows into full-width arrays of styled cells.
    pub(super) fn find(parser: &mut Parser, query: &str, older: bool) -> bool {
        let (screen, history) = parser.screen_and_callbacks_mut();
        if !history.enabled
            || screen.alternate_screen()
            || query.is_empty()
            || query.len() > 256
            || query.chars().any(char::is_control)
        {
            return false;
        }
        let Some(distance) = history.locate(screen, query, older) else {
            return false;
        };
        history.seek(screen, distance.max(0) as usize);
        history.selected = Some((query.to_owned(), distance));
        true
    }

    fn locate(&self, screen: &vt100::Screen, query: &str, older: bool) -> Option<isize> {
        let back = self.len() + screen.scrollback_len();
        let count = back + usize::from(screen.size().0.get());
        let mut recent = String::new();
        let start = match &self.selected {
            Some((last, d)) if last == query => {
                let index = (back as isize - d) as usize;
                if older { index + count - 1 } else { index + 1 }
            }
            _ => {
                if older {
                    count - 1
                } else {
                    0
                }
            }
        };
        for n in 0..count {
            let i = if older { start + count - n } else { start + n } % count;
            let text = if i < self.len() {
                self.row(i)
            } else {
                if !screen.read_physical_row(i - self.len(), &mut recent) {
                    return None;
                }
                recent.as_str()
            };
            if text.contains(query) {
                return Some(back as isize - i as isize);
            }
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample(enabled: bool) -> Parser {
        Parser::new_with_callbacks(
            4.try_into().unwrap(),
            24.try_into().unwrap(),
            RECENT,
            History::new(enabled),
        )
    }

    fn packet(parser: &Parser) -> Vec<u8> {
        super::super::encode(parser.screen(), parser.callbacks(), None)
    }

    #[test]
    fn long_history_wraps_without_truncating_the_high_bit() {
        let mut p = sample(true);
        for i in 0..100_010 {
            History::process(&mut p, format!("item{i:06}!\r\n").as_bytes());
        }
        assert!(History::scroll(&mut p, Some(i32::MAX)));
        let buf = packet(&p);
        assert_eq!(buf[8] & 17, 17);
        assert_eq!(
            u16::from_be_bytes([buf[9], buf[10]]) as usize + 65536,
            100_000
        );
        assert!(buf[28..].starts_with(b"item000007!"));
        assert!(!History::find(&mut p, "item000006!", true));
        assert_eq!(buf, packet(&p));
        assert!(History::find(&mut p, "item000010!", true));
        History::process(&mut p, b"fresh\r\n");
        assert!(packet(&p)[28..].starts_with(b"item000010!"));
        assert!(History::find(&mut p, "item098005!", true));
        let buf = packet(&p);
        for i in 98005..=98008 {
            let needle = format!("item{i:06}!");
            assert!(buf.windows(needle.len()).any(|s| s == needle.as_bytes()));
        }
        assert!(History::scroll(&mut p, None));
        assert_eq!(p.callbacks().offset(p.screen()), 0);
    }

    #[test]
    fn keyboard_resize_changes_distance_but_trim_keeps_the_archived_match() {
        let mut p = Parser::new_with_callbacks(
            29.try_into().unwrap(),
            96.try_into().unwrap(),
            RECENT,
            History::new(true),
        );
        History::process(&mut p, b"prompt\r\ninicio-123\r\n");
        for i in 1..=100_000 {
            History::process(&mut p, format!("{i}\r\n").as_bytes());
        }
        History::process(&mut p, b"fin-123\r\nnebula $ ");
        assert!(History::find(&mut p, "inicio-123", true));
        let first = p.callbacks().offset(p.screen());
        assert!(first > 99_000);
        for height in [17u16, 29, 22, 31, 29] {
            History::resize(&mut p, height.try_into().unwrap(), 96.try_into().unwrap());
            let distance = p.callbacks().offset(p.screen());
            assert_eq!(distance + height as usize, first + 29);
            let before = packet(&p);
            assert_eq!(p.callbacks().highlight(), Some(0));
            assert!(before[28..].starts_with(b"inicio-123"));
            History::compact(&mut p);
            assert_eq!(packet(&p), before);
            assert_eq!(p.callbacks().offset(p.screen()), distance);
        }
        assert!(History::scroll(&mut p, Some(-500)));
        assert!(packet(&p)[28..].starts_with(b"500"));
    }

    #[test]
    fn pressure_preserves_recent_and_archived_matches_and_append() {
        let mut p = Parser::new_with_callbacks(
            24.try_into().unwrap(),
            100.try_into().unwrap(),
            RECENT,
            History::new(true),
        );
        for i in 0..100_010 {
            History::process(&mut p, format!("\x1b[34m猫{i:06}!\x1b[m \r\n").as_bytes());
        }
        for _ in 0..80 {
            assert!(History::scroll(&mut p, Some(24)));
        }
        assert!(History::find(&mut p, "猫099000!", true));
        let selected = packet(&p);
        assert!(History::compact(&mut p) > 2_000_000);
        assert_eq!(History::compact(&mut p), 0);
        assert_eq!(selected, packet(&p));
        assert!(p.screen().cell(23, 99).is_some());
        assert!(History::find(&mut p, "猫000010!", true));
        let oldest = packet(&p);
        assert!(History::compact(&mut p) > 0);
        assert_eq!(oldest, packet(&p));
        assert!(History::find(&mut p, "猫099000!", true));
        assert_eq!(selected, packet(&p));
        History::scroll(&mut p, None);
        History::process(&mut p, b"still live\r\n");
        assert!(p.screen().contents().contains("still live"));
        assert!(History::find(&mut p, "猫000010!", true));
    }

    #[test]
    fn pressure_during_alternate_screen_preserves_private_styles_and_wraps() {
        let mut p = sample(false);
        let data = "0123456789abcdef01234567ABC\r\n\x1b[41m\x1b[K\x1b[m\r\n猫Áe\u{301} \r\n";
        History::process(&mut p, data.repeat(600).as_bytes());
        let mut snapshots = Vec::new();
        for _ in 0..100 {
            assert!(History::scroll(&mut p, Some(4)));
            snapshots.push(packet(&p));
        }
        History::process(&mut p, b"\x1b[?1049hother");
        let alternate = packet(&p);
        assert!(History::compact(&mut p) > 0);
        assert_eq!(alternate, packet(&p));
        History::process(&mut p, b"\x1b[?1049l");
        History::scroll(&mut p, None);
        for frame in snapshots {
            assert!(History::scroll(&mut p, Some(4)));
            assert_eq!(frame, packet(&p));
        }
        assert!(p.callbacks().pages.is_empty());
        assert!(!History::find(&mut p, "ABC", true));
    }

    #[test]
    fn search_across_boundary_and_visible_rows_in_both_directions() {
        let mut p = sample(true);
        History::process(&mut p, "\x1b[31m猫Á\x1b[m-old\r\n".as_bytes());
        History::process(&mut p, &b"x\r\n".repeat(2080));
        History::process(&mut p, "猫Á-mid\r\nlast\r\n猫Á-new".as_bytes());
        for (older, expected, highlight) in [
            (true, "new", 3),
            (true, "mid", 1),
            (true, "old", 0),
            (true, "new", 3),
            (false, "old", 0),
        ] {
            assert!(History::find(&mut p, "猫Á", older));
            let bytes = packet(&p);
            assert_eq!(bytes[8] & 33, 33);
            assert_eq!(bytes[5], highlight);
            assert!(bytes.windows(3).any(|s| s == expected.as_bytes()));
        }
        assert_eq!(p.callbacks().row(0), "猫Á-old");
        for height in [12, 3, 4] {
            History::resize(&mut p, height.try_into().unwrap(), 24.try_into().unwrap());
            assert!(packet(&p)[28..].starts_with("猫Á-old".as_bytes()));
            assert_eq!(p.callbacks().highlight(), Some(0));
        }
        History::process(&mut p, b"\x1b[?1049h");
        assert!(!History::find(&mut p, "猫Á", true));
        assert_eq!(p.callbacks().offset(p.screen()), 0);
        History::process(&mut p, b"\x1b[?1049l");
        assert!(History::find(&mut p, "old", true));
        History::process(&mut p, b"\x1b[3");
        History::process(&mut p, b"Jnext\r\n");
        assert_eq!(p.callbacks().len(), 0);
        assert!(!History::find(&mut p, "old", true));
    }

    #[test]
    fn physical_rows_match_every_viewport_without_moving_the_cursor() {
        let mut p = sample(true);
        // Include a wrap, a colored blank, an explicit trailing space, a
        // wide glyph, a combining character, tab stops and overwritten text.
        let data = "0123456789abcdef01234567ABC\r\n\x1b[41m\x1b[K\x1b[m\r\n\
                    trailing \r\n猫Áe\u{301}\tX\r\nold\rnew\r\n";
        History::process(&mut p, data.repeat(420).as_bytes());
        for (rows, cols) in [(4, 24), (17, 8), (5, 320), (2, 11)] {
            History::resize(&mut p, rows.try_into().unwrap(), cols.try_into().unwrap());
            History::scroll(&mut p, Some(17));
            let before = packet(&p);
            let screen = p.screen();
            let mut reference = screen.clone();
            let mut text = String::new();
            let last = screen.scrollback_len();
            let mut offset = last;
            loop {
                reference.set_scrollback(offset);
                for (n, visible) in reference.rows(0, cols).enumerate() {
                    assert!(screen.read_physical_row(last - offset + n, &mut text));
                    assert_eq!(text, visible);
                }
                for row in 0..rows {
                    let mut cells = reference.cells_in_row(row);
                    for col in 0..cols {
                        assert_eq!(cells.next(), reference.cell(row, col).map(|c| (col, c)));
                    }
                    assert!(cells.next().is_none());
                }
                if offset == 0 {
                    break;
                }
                offset = offset.saturating_sub(usize::from(rows));
            }
            assert!(!screen.read_physical_row(last + usize::from(rows), &mut text));
            assert!(text.is_empty());
            assert_eq!(before, packet(&p));
        }
    }

    #[test]
    fn misses_and_wraps_preserve_selection_and_live_input() {
        let mut p = sample(true);
        History::process(&mut p, b"0123456789abcdef01234567ABC\r\n");
        History::process(&mut p, b"second\r\nlast\r\nnew\r\nlive");
        assert!(!History::find(&mut p, "67ABC", true));
        assert!(History::find(&mut p, "ABC", true));
        let selected = packet(&p);
        assert!(selected[28..].starts_with(b"ABC"));
        for query in ["not here", "Abc", "\n", "", &"x".repeat(257)] {
            assert!(!History::find(&mut p, query, false));
            assert_eq!(packet(&p), selected);
        }
        History::scroll(&mut p, None);
        History::process(&mut p, b"-ok");
        assert!(p.screen().contents().ends_with("live-ok"));
    }

    #[test]
    fn private_disabled_and_long_lines_obey_byte_quota() {
        let mut p = sample(false);
        History::process(&mut p, &b"secret\r\n".repeat(2500));
        assert!(!History::find(&mut p, "secret", true));
        assert!(p.callbacks().pages.is_empty());
        let mut p = Parser::new_with_callbacks(
            4.try_into().unwrap(),
            120.try_into().unwrap(),
            RECENT,
            History::new(true),
        );
        let line = format!("{}\r\n", "Z".repeat(100));
        for _ in 0..47000 {
            History::process(&mut p, line.as_bytes());
        }
        assert!(p.callbacks().bytes <= LIMIT);
        assert!((41000..42000).contains(&p.callbacks().len()));
        assert_eq!(p.callbacks().row(0), "Z".repeat(100));
        History::process(&mut p, b"\x1bc");
        assert_eq!(p.callbacks().len(), 0);
    }
}
