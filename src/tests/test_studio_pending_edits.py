"""Static checks on how the editor page handles unapplied edits. The behaviour itself is exercised in a browser by
tests/studio-scenario-browser.mjs; these only catch the page losing the pieces that behaviour depends on."""
from pathlib import Path
import unittest

import engine

PAGE = (Path(engine.ROOT) / 'scenario-studio.html').read_text()


class EditorPendingEdits(unittest.TestCase):
    def test_no_apply_button_refuses_because_another_kind_of_edit_is_pending(self):
        for old in ('Apply gameplay profile edits before using the scenario fields.',
                    'Apply text edits before changing gameplay profiles.',
                    'Apply gameplay profile edits before editing the JSON.'):
            self.assertNotIn(old, PAGE)
        for needle in ("function fields(){if(!valid)return;const d=structuredClone(valid.scenario);applyText(d);if(profileDirty&&!applySettings(d))return;validate(d);}",
                       "if(profileDirty&&!applySettings(d))return;validate(d);}\nfunction fields()",
                       "else{d=structuredClone(valid.scenario);if(dirty)applyText(d);}",
                       "changedProfiles();if(applySettings(d))validate(d);"):
            self.assertEqual(PAGE.count(needle), 1, needle)

    def test_the_saved_draft_keeps_unapplied_settings(self):
        for needle in ("scenario:valid?.scenario,dirty,profileDirty,",
                       "settings:profileDirty?{checks:Object.fromEntries(Object.keys(profiles).map(k=>[k,$(k).checked])),values:Object.fromEntries(SETTING_VALUES.map(k=>[k,$(k).value]))}:null",
                       "say('Apply the gameplay profile edits before exporting.');preserve();}",
                       "if(saved?.profileDirty&&saved.settings){",
                       "if(!dirty&&!profileDirty)say('Studio editor is ready.');"):
            self.assertEqual(PAGE.count(needle), 1, needle)
        self.assertEqual(PAGE.count("const SETTING_VALUES=['choice-surface-version','town-service-faults','mail-window','choice-rounds','choice-order'];"), 1)

    def test_an_import_and_a_base_both_ask_before_replacing_the_draft(self):
        self.assertEqual(PAGE.count("if(valid&&!confirm('Replace the browser draft with this base? Export anything you want to keep first.'))return;"), 1)
        self.assertEqual(PAGE.count("'Replace the browser draft with this file? Export anything you want to keep first.')){$('import').value='';return;}"), 1)
        self.assertNotIn("if(dirty&&!confirm('Discard pending text edits and import this draft?'))return;", PAGE)


if __name__ == '__main__':
    unittest.main()
