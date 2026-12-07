import os
import plistlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="jackoverride-installer-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.app = self.root / "JackOverride.app"
        executable = self.app / "Contents/MacOS/JackOverride"
        executable.parent.mkdir(parents=True)
        (self.app / "Contents/Info.plist").write_bytes(plistlib.dumps({
            "CFBundleIdentifier": "local.cs4208.output-menu",
            "CFBundleExecutable": "JackOverride",
            "CFBundlePackageType": "APPL",
        }))
        self.marker = self.app / "Contents/Resources/version"
        self.marker.parent.mkdir()
        self.marker.write_text("first")
        source = self.root / "fake.c"
        source.write_text(r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "--can-install"))
        return getenv("TEST_RUNNING") ? 1 : 0;
    if (!strcmp(argv[1], "--enable-login")) {
        FILE *f = fopen(getenv("TEST_TRACE"), "w");
        if (!f) return 1;
        fprintf(f, "%s", argv[0]);
        fclose(f);
        const char *result = getenv("TEST_REGISTER_RESULT");
        return result ? atoi(result) : 0;
    }
    return 2;
}
''')
        subprocess.run(["xcrun", "clang", str(source), "-o", str(executable)], check=True)
        self.sign()
        self.script = self.root / "Instalar-JackOverride.command"
        shutil.copyfile(Path(__file__).parent / self.script.name, self.script)
        self.trace = self.root / "trace"
        self.environment = dict(os.environ, HOME=str(self.home), TEST_TRACE=str(self.trace))
        for key in ("TEST_RUNNING", "TEST_REGISTER_RESULT"):
            self.environment.pop(key, None)
        self.destination = self.home / "Applications/JackOverride.app"

    def sign(self):
        subprocess.run(["codesign", "--force", "--sign", "-", str(self.app)],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def install(self):
        return subprocess.run(["sh", str(self.script)], env=self.environment,
                              text=True, capture_output=True)

    def test_installs_registers_from_destination_and_preserves_upgrade_backup(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.trace.read_text(),
                         str(self.destination / "Contents/MacOS/JackOverride"))
        self.assertEqual((self.destination / "Contents/Resources/version").read_text(), "first")
        self.marker.write_text("second")
        self.sign()
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.destination / "Contents/Resources/version").read_text(), "second")
        backups = list((self.home / "Applications").glob(
            ".JackOverride-install.*/JackOverride.previous.app/Contents/Resources/version"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "first")

    def test_approval_is_not_reported_as_success(self):
        self.environment["TEST_REGISTER_RESULT"] = "3"
        result = self.install()
        self.assertEqual(result.returncode, 3)
        self.assertTrue(self.destination.is_dir())
        self.assertIn("NO esta confirmado", result.stderr)
        self.assertNotIn("Instalacion completada", result.stdout)

    def test_running_app_and_invalid_signature_do_not_replace_destination(self):
        self.environment["TEST_RUNNING"] = "1"
        self.assertNotEqual(self.install().returncode, 0)
        self.assertFalse(self.destination.exists())
        del self.environment["TEST_RUNNING"]
        self.marker.write_text("modified after signing")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertFalse(self.destination.exists())

    def test_refuses_symlink_and_unrelated_destination(self):
        self.destination.parent.mkdir()
        unrelated = self.root / "unrelated"
        unrelated.mkdir()
        self.destination.symlink_to(unrelated)
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(list(unrelated.iterdir()), [])
        self.destination.unlink()
        self.destination.mkdir()
        (self.destination / "Contents").mkdir()
        metadata = self.destination / "Contents/Info.plist"
        metadata.write_bytes(plistlib.dumps({"CFBundleIdentifier": "another.app"}))
        original = metadata.read_bytes()
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(metadata.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
