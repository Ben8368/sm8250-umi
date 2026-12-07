"""Gate the lab build on host PD, SMB5 and BQ25970 regressions."""
import shutil
import subprocess

if not shutil.which('cc'):
    raise SystemExit('A host C compiler is required for the charging regressions')
subprocess.run(['git', 'apply', '--', here / 'smb5-host-fixture.patch'], cwd=inputs, check=True)
for name in ('bq25970', 'fixed_pd', 'pd_diagnostics', 'wired_interfaces', 'charge_policy'):
    subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests',
                    '-p', f'test_{name}.py', '-v'], cwd=inputs, check=True)
