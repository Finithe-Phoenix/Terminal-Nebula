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
        let target = delta.map_or(0, |d| old.saturating_add_signed(d as isize));
        history.seek(screen, target);
        history.selected.take().is_some() || old != history.offset(screen)
    }

    // Temporary viewport reads are restricted to the recent styled region.
    // Search older pages in place, one physical row at a time, wrapping once.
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
        let (height, width) = screen.size();
        let height = usize::from(height.get());
        let previous = screen.scrollback();
        let mut offset = screen.scrollback_len();
        let back = history.len() + offset;
        let count = back + height;
        let mut recent = Vec::with_capacity(offset + height);
        while offset > 0 {
            screen.set_scrollback(offset);
            recent.extend(screen.rows(0, width.get()).take(offset.min(height)));
            offset = offset.saturating_sub(height);
        }
        screen.set_scrollback(0);
        recent.extend(screen.rows(0, width.get()));
        let start = match &history.selected {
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
            let text = if i < history.len() {
                history.row(i)
            } else {
                &recent[i - history.len()]
            };
            if text.contains(query) {
                history.seek(screen, back.saturating_sub(i));
                history.selected = Some((query.to_owned(), back as isize - i as isize));
                return true;
            }
        }
        screen.set_scrollback(previous);
        false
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
