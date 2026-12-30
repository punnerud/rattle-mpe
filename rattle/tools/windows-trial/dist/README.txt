Rattle MPE for x86-64 Windows - EXPERIMENTAL, NOT VERIFIED

Nothing about this build is proved. Without --prove no contract and no proof is checked, and even safe code can
corrupt memory. With --prove, Rattle MPE for Linux, installed under WSL 2, checks the contracts and proofs of the same
sources before the Windows program is built; nothing is proved about the Windows executable. To install it there:
    wsl -- sh -c "curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh"
Sources that ask which system they are compiled for (cfg(windows), cfg(unix), ...) are refused.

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
