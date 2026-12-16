@echo off
rem Called by ErpMaster.dtsx for every Python and proc step (03-etl.md § 7, EDW DEC-35):
rem   run_step.cmd <BatchID> <StepName>
rem Runs from the repo root with the project's virtual environment; the exit code is the step's result.
setlocal
cd /d "%~dp0.."
set PYTHONPATH=python
".venv\Scripts\python.exe" -m orchestration.step --batch-id %1 --step %2
exit /b %ERRORLEVEL%
