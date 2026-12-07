import hashlib
import shutil
import subprocess
import sys
from pathlib import Path


def build_pip_layer(requirements_file, python_version):
    """Install Linux x86_64 wheels for a Lambda layer and return its folder.

    Doesn't use CDK bundling: that renames a folder inside cdk.out, which fails
    with EPERM on Windows if another program has the folder open.
    The result is reused until the requirements or Python version change.
    """
    requirements = Path(requirements_file)
    key = hashlib.sha256(requirements.read_bytes() + python_version.encode()).hexdigest()[:12]
    layer_dir = Path(".cdk.staging") / f"layer-{key}"
    done_marker = Path(".cdk.staging") / f"layer-{key}.done"

    if not (done_marker.exists() and layer_dir.exists()):
        shutil.rmtree(layer_dir, ignore_errors=True)
        subprocess.run(
            [
                sys.executable, "-m", "pip", "install", "--quiet",
                "--disable-pip-version-check", "--no-compile", "--upgrade",
                "-r", str(requirements),
                "--target", str(layer_dir / "python"),
                "--platform", "manylinux2014_x86_64",
                "--implementation", "cp",
                "--python-version", python_version,
                "--only-binary=:all:",
            ],
            check=True,
        )
        done_marker.touch()

    return str(layer_dir)
