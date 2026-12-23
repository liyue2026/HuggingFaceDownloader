## Summary

<!-- Briefly describe what this pull request changes and why. -->

## Verification Checklist

- [ ] Offline tests pass: `python -m pytest tests/ -m "not live" -q`
- [ ] Translation keys and `{placeholders}` are synced across all files in `src/hf_downloader/locales/` (`python -m pytest tests/test_i18n.py -q`)
- [ ] No `PySide6` imports added inside `src/hf_downloader/core/`
- [ ] No machine-specific absolute paths or plaintext tokens introduced
- [ ] Added or updated screenshots/tests if UI behavior changed
