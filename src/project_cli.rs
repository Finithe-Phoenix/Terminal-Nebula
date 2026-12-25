use neb_core::workspace::{self, Catalog, Pane, Profile, Workspace};
use std::{env, ffi::OsString, io, path::Path};

pub const HELP: &str = "neb workspace list | save NOMBRE [RUTA ...] | show NOMBRE
neb workspace import ARCHIVO | export NOMBRE [ARCHIVO] | open NOMBRE";

fn local_path(home: &Path, input: &Path) -> io::Result<String> {
    let dir = if input.is_absolute() {
        input.to_owned()
    } else {
        env::current_dir()?.join(input)
    };
    let parts = dir
        .strip_prefix(home)
        .map_err(|_| io::Error::other("ruta fuera de HOME"))?;
    let parts: std::path::PathBuf = parts.components().collect();
    let s = parts
        .to_str()
        .ok_or_else(|| io::Error::other("la ruta debe ser UTF-8"))?;
    Ok(if s.is_empty() {
        ".".to_owned()
    } else {
        s.to_owned()
    })
}

pub fn dispatch(args: &[OsString]) -> io::Result<i32> {
    if env::var_os("NEBULA_PRIVATE").is_some() {
        return Err(io::Error::other(
            "proyectos desactivados en pestañas privadas",
        ));
    }
    let home = env::home_dir().ok_or_else(|| io::Error::other("falta HOME"))?;
    let catalog = Catalog::new(&home, &crate::root()?)?;
    let name = || {
        args.get(1)
            .and_then(|s| s.to_str())
            .ok_or_else(|| io::Error::other(HELP))
    };
    match (
        args.first().and_then(|v| v.to_str()).unwrap_or(""),
        args.len(),
    ) {
        ("list", 1) => {
            for project in catalog.list()? {
                println!("{project}");
            }
        }
        ("save", 2..=6) => {
            let paths = if args.len() == 2 {
                vec![env::current_dir()?]
            } else {
                args[2..].iter().map(std::path::PathBuf::from).collect()
            };
            let mut panes = Vec::new();
            for (i, input) in paths.iter().enumerate() {
                panes.push(Pane {
                    title: format!("Panel {}", i + 1),
                    dir: local_path(&catalog.home, input)?,
                    profile: Profile::Shell,
                    startup: String::new(),
                });
            }
            let project = Workspace {
                version: 1,
                name: name()?.into(),
                columns: true,
                split_x: 50,
                split_y: 50,
                focus: 1,
                panes,
            };
            catalog.save(&project)?;
            println!("Guardado {}", project.name);
        }
        ("import", 2) => {
            let data = workspace::read_file(Path::new(&args[1]))?;
            let project = Workspace::parse(&data, &catalog.home)?;
            catalog.save(&project)?;
            println!("Importado {}", project.name);
        }
        ("show" | "export", 2) => print!("{}", catalog.load(name()?, None)?.1),
        ("export", 3) => workspace::publish(Path::new(&args[2]), &catalog.load(name()?, None)?.1)?,
        ("open", 2) => open(&catalog, name()?, false)?,
        #[cfg(not(feature = "apk-tools"))]
        ("open", 3) if args[2] == "--start" => open(&catalog, name()?, true)?,
        _ => return Err(io::Error::other(HELP)),
    }
    Ok(0)
}

#[cfg(feature = "apk-tools")]
fn open(catalog: &Catalog, name: &str, _: bool) -> io::Result<()> {
    catalog.load(name, None)?;
    // Advisory only. The app looks up the name again and always shows a
    // review dialog. Never transfer shell text or approval through this pipe.
    if env::var_os("NEBULA_PREVIEW_FD").as_deref() != Some(std::ffi::OsStr::new("9")) {
        return Err(io::Error::other(
            "abre el proyecto desde la terminal de Nebula",
        ));
    }
    let request = format!("workspace {name}\0");
    // SAFETY: write borrows exactly request.len() bytes for this syscall.
    if unsafe { nix::libc::write(9, request.as_ptr().cast(), request.len()) }
        != request.len() as isize
    {
        return Err(io::Error::other("no se pudo solicitar la vista previa"));
    }
    println!("Revisa {name} en Nebula");
    Ok(())
}

#[cfg(not(feature = "apk-tools"))]
fn open(catalog: &Catalog, name: &str, start: bool) -> io::Result<()> {
    use std::{
        fs::File,
        io::{BufRead, BufReader, Write},
    };
    let (project, text) = catalog.load(name, None)?;
    let has_commands = project.panes.iter().any(|p| !p.startup.is_empty());
    if has_commands && start {
        let mut tty = File::options().read(true).write(true).open("/dev/tty")?;
        writeln!(tty, "Proyecto {name}. Se ejecutarán estas órdenes una vez.")?;
        for pane in &project.panes {
            writeln!(tty, "{}  [{}]  {:?}", pane.title, pane.dir, pane.startup)?;
        }
        write!(tty, "Para autorizarlas escribe EJECUTAR {name} > ")?;
        tty.flush()?;
        let mut reply = String::new();
        BufReader::new(tty).read_line(&mut reply)?;
        if reply.trim_end() != format!("EJECUTAR {name}") {
            return Err(io::Error::other("cancelado"));
        }
    } else if has_commands {
        println!("Inicio omitido. Usa --start para revisar y autorizar una vez.");
    }
    let (mut checked, _) = catalog.load(name, Some(&text))?;
    if !start {
        for p in &mut checked.panes {
            p.startup.clear();
        }
    }
    crate::live::open_project(&crate::root()?.join("live"), &catalog.home, &checked)
}
