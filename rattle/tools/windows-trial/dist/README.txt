Rattle MPE for x86-64 Windows - EXPERIMENTAL, NOT VERIFIED

Nothing about this build is proved, and it proves nothing about your program. --prove isn't there yet: no contract
and no proof is checked, and even safe code can corrupt memory. For proofs, use Rattle MPE for Linux under WSL 2.

Install (no administrator)
    powershell -ExecutionPolicy RemoteSigned -File install.ps1 -Zip rattle-windows-x64-experimental.zip -Sha256 SUM
with SUM the sha256 published beside the zip. It installs into %LOCALAPPDATA%\rattle-mpe and adds that folder to
your user's PATH. Open a new terminal afterwards.

A first program, in hello.rt:
    fn main() -> u8 { println!("Hello from Rattle"); 0 }
then
    rattle hello.rt -o hello.exe
    .\hello.exe

Several crates: `rattle build app.crates -o app.exe` (see `rattle --help`).

The programs are not signed, so Windows may show a SmartScreen warning ("Windows protected your PC"), and a virus
scanner may look twice at them. A program that rattle builds is not signed either.

Uninstall
    powershell -ExecutionPolicy RemoteSigned -File "%LOCALAPPDATA%\rattle-mpe\install.ps1" -Uninstall

Apache-2.0. See LICENSE and NOTICE, and the folder notices.
