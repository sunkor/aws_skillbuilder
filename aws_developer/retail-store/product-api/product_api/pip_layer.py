import subprocess
import sys

import jsii
from aws_cdk import ILocalBundling


@jsii.implements(ILocalBundling)
class PipLayerBundling:
    """Installs Linux x86_64 wheels for a Lambda layer, so Docker isn't needed."""

    def __init__(self, requirements_file, python_version):
        self.requirements_file = requirements_file
        self.python_version = python_version

    def try_bundle(self, output_dir, *, image=None, **kwargs):
        subprocess.run(
            [
                sys.executable, "-m", "pip", "install", "--quiet",
                "--disable-pip-version-check",
                "-r", self.requirements_file,
                "--target", f"{output_dir}/python",
                "--platform", "manylinux2014_x86_64",
                "--implementation", "cp",
                "--python-version", self.python_version,
                "--only-binary=:all:",
            ],
            check=True,
            stdout=sys.stderr,  # stdout must stay clear for jsii
        )
        return True
