@rem CONTEXT: Builds the submitted standalone furnace simulation from its locked dependencies.
@echo off
setlocal
cd /d "%~dp0.."
set "CARGO_TARGET_DIR=%CD%\target"
cargo build --locked --release
exit /b %errorlevel%
