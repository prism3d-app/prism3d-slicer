//! Reproduce just the explicit-bed `resolve` in the pinned app's u1_reference.rs.
//! Keep the unmodified app verifier, sandbox supervisor and launcher in the loop.

use slicer_service::{
    orca::Orca,
    sandbox::{Sandbox, Tool},
};
use std::{ffi::OsString, io::Write, path::Path};
use tokio::io::AsyncReadExt;

const ROOT: &str = "/opt/orca-proof";
const LAUNCHER: &str = "/usr/local/bin/slicer-launch";
const SCRATCH: &str = "/run/slicer";
const LIMIT: u64 = 512 * 1024;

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
    let args = [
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
        &format!("{profiles}/filament/Generic PLA @U1 0.4 nozzle.json"),
        "--curr-bed-type",
        "Textured PEI Plate",
        "--arrange",
        "0",
        "--orient",
        "0",
        "--export-settings",
        "u1.json",
        "--",
        "/box.stl",
    ]
    .map(OsString::from);
    let output = sandbox.run(Path::new("/box.stl"), &args).await.unwrap();
    let mut json = Vec::new();
    output
        .open("u1.json".as_ref())
        .await
        .unwrap()
        .take(LIMIT + 1)
        .read_to_end(&mut json)
        .await
        .unwrap();
    assert!(!json.is_empty() && json.len() as u64 <= LIMIT);
    drop(output);
    assert!(Path::new(SCRATCH).read_dir().unwrap().next().is_none());
    std::io::stdout().write_all(&json).unwrap();
}
