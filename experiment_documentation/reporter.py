import subprocess
from datetime import datetime

def write_git_report(repo_path, out_file):
    with open(out_file, "w") as f:
        for cmd in [
            ["git", "status"],
            ["git", "log", "-1", "--oneline"],
            ["git", "diff", "HEAD"],
        ]:
            f.write(f"$ {' '.join(cmd)}\n")
            f.write(subprocess.check_output(cmd, cwd=repo_path, text=True))
            f.write("\n\n")

def write_args_report(args_dict, out_file):
    with open(out_file, "w") as f:
        f.write(f"Report generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        for key, value in args_dict.items():
            f.write(f"{key}: {value}\n")
