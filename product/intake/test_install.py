"""Offline integrity checks on disposable copies of the built product."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import zipfile


def test(package):
    if not __debug__:
        raise SystemExit('No -O')
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/'中文 路径'
        with zipfile.ZipFile(package) as z:
            assert all((folder/name).resolve().is_relative_to(folder.resolve()) for name in z.namelist())
            z.extractall(folder)
        root=folder/'CostPilot'
        spec=importlib.util.spec_from_file_location('rc1start',root/'start.py')
        launcher=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        launcher.verify()
        def reject():
            try:
                launcher.verify()
            except SystemExit as e:
                assert '校验失败' in str(e)
                return
            raise AssertionError('Broken install accepted')
        for name in ['web/studio.js','brain/stock_quote.py','brain/custom_board.py','brain/delivery.py','brain/review_gerber.py','brain/intake.py','brain/planning.py','brain/pcb_router.py','brain/pcb_design.py','brain/sheet_packages.py','brain/sheet_logic.py','brain/sheet_native.py','brain/pdf_reader.zip','brain/intake_ocr.ps1','Start_AI.cmd','VERSION.json','samples/led.json']:
            target=root/name
            saved=target.read_bytes()
            target.write_bytes(saved+b'!')
            reject()
            target.write_bytes(saved)
        table=root/'SHA256SUMS'
        data=table.read_bytes()
        table.write_bytes(b''.join(data.splitlines(True)[:-1]))
        reject()
        table.write_bytes(data)
        target=root/'brain/BANK30_ONLY'
        saved=target.read_bytes()
        target.unlink()
        reject()
        target.write_bytes(saved)
        launcher.verify()
        (root/'scripts/stale.py').write_bytes(b'')
        reject()
        print('INTEGRITY MATCH | 20 invalid installations rejected | clean copy restored before stale-file test')


if __name__=='__main__':
    test(Path(sys.argv[1]))
