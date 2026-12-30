//! Reproduce explicit-bed `resolve` in the pinned app's u1_reference.rs.
//! The candidate experiment also requests a one-plate slice and receipt.
//! Keep the unmodified app verifier, sandbox supervisor and launcher in the loop.

use slicer_service::{
    orca::Orca,
    sandbox::{ResultDirectory, Sandbox, Tool},
};
use std::{ffi::OsString, io::Write, path::Path};
use tokio::io::AsyncReadExt;

const ROOT: &str = "/opt/orca-proof";
const LAUNCHER: &str = "/usr/local/bin/slicer-launch";
const SCRATCH: &str = "/run/slicer";
const LIMIT: u64 = 512 * 1024;

async fn read(output: &ResultDirectory, name: &str, limit: u64) -> String {
    let mut text = String::new();
    output
        .open(name.as_ref())
        .await
        .unwrap()
        .take(limit + 1)
        .read_to_string(&mut text)
        .await
        .unwrap();
    assert!(!text.is_empty() && text.len() as u64 <= limit);
    text
}

// Only fixed test arguments, never a caller-supplied option or file.
fn support_options(args: &mut Vec<OsString>, fixture: Option<&str>) {
    if matches!(fixture, Some("tree" | "supported" | "dual")) {
        args.push("--enable-support".into());
    }
    if matches!(fixture, Some("supported" | "dual")) {
        args.extend(["--support-type", "normal(auto)"].map(OsString::from));
    }
    if fixture == Some("dual") {
        args.extend(
            [
                "--support-filament",
                "2",
                "--support-interface-filament",
                "2",
            ]
            .map(OsString::from),
        );
    }
}

#[tokio::main(flavor = "current_thread")]
async fn main() {
    // Admission checks the complete read-only installation before any execution.
    // The adapter's sandbox is private; probe the identical tool for export.
    Orca::probe_stock_u1(LAUNCHER.into(), ROOT.into(), SCRATCH.into(), 256)
        .await
        .expect("stock runtime, profiles and isolation must verify");
    let tool = Tool {
        executable: Path::new(ROOT).join("bin/orca-slicer"),
        runtime: ROOT.into(),
        loader: "/lib/ld-linux-aarch64.so.1".into(),
    };
    let sandbox = Sandbox::probe(LAUNCHER.into(), tool, SCRATCH.into(), 256)
        .await
        .unwrap();
    let profiles = "/opt/orca-proof/resources/profiles/Snapmaker";
    let fixture = std::env::args().nth(1);
    let input = match fixture.as_deref() {
        None | Some("pair" | "original") => "/box.stl",
        Some("moved") => "/moved/box.stl",
        Some("south") => "/south/box.stl",
        Some("west") => "/west/box.stl",
        Some("unsupported" | "tree" | "supported" | "dual") => "/ledge/box.stl",
        _ => panic!("unknown fixture"),
    };
    let pair = fixture.as_deref() == Some("pair");
    let dual = fixture.as_deref() == Some("dual");
    let slice = fixture.is_some() && !pair;
    let pla = format!("{profiles}/filament/Generic PLA @U1 0.4 nozzle.json");
    let filaments = if pair || dual {
        format!("{pla};{pla}")
    } else {
        pla
    };
    let mut args = Vec::from(
        [
            "--datadir",
            ".",
            "--outputdir",
            ".",
            "--load-settings",
            &format!(
                "{profiles}/machine/Snapmaker U1 (0.4 nozzle).json;\
                 {profiles}/process/0.20 Standard @Snapmaker U1 (0.4 nozzle).json"
            ),
            "--load-filaments",
            &filaments,
            "--curr-bed-type",
            "Textured PEI Plate",
            "--arrange",
            "0",
            "--orient",
            "0",
            "--export-settings",
            "u1.json",
        ]
        .map(OsString::from),
    );
    support_options(&mut args, fixture.as_deref());
    if slice {
        args.extend(["--slice", "1"].map(OsString::from));
    }
    args.extend(["--", input].map(OsString::from));
    let output = sandbox.run(Path::new(input), &args).await.unwrap();
    let settings = read(&output, "u1.json", LIMIT).await;
    let json = if slice {
        serde_json::json!({
            "settings": settings,
            "gcode": read(&output, "plate_1.gcode", LIMIT).await,
            "receipt": read(&output, "result.json", 64 * 1024).await,
        })
        .to_string()
    } else {
        settings
    };
    drop(output);
    assert!(Path::new(SCRATCH).read_dir().unwrap().next().is_none());
    std::io::stdout().write_all(json.as_bytes()).unwrap();
}
