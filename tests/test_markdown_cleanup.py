from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from uuid import uuid4

from pdf2epub.epub_builder import build_epub_from_document
from pdf2epub.markdown_cleanup import clean_markdown_document, render_clean_markdown


SAMPLE_MARKDOWN = """## Page 1

THE
ESSENTIAL
WRITINGS
OF
CHRISTIAN
MYSTICISM

Edited and with an Introduction
by Bernard McGinn

<!-- pagebreak -->

## Page 2

The image provided is too blurry and low-resolution to accurately recognize any text. It appears to be a blank or heavily blurred page with no visible content. Therefore, no text can be extracted from this image.

<!-- pagebreak -->

## Page 3

2006 Modern Library Paperback Edition

Compilation copyright Â© 2006 by Random House, Inc.
LIBRARY OF CONGRESS CATALOGING-IN-PUBLICATION DATA
ISBN 0-8129-7421-2

<!-- pagebreak -->

## Page 4

CONTENTS

PART ONE 3
SECTION FOUR: INNER AND OUTER PRACTICES 123
8. THE WAY OF THE PILGRIM 140

<!-- pagebreak -->

## Page 5

PART ONE

FOUNDATIONS OF MYSTICAL PRACTICE

<!-- pagebreak -->

## Page 6

THE ESSENTIAL WRITINGS OF CHRISTIAN MYSTICISM
SECTION FOUR

INNER AND
OUTER PRACTICES

Along with prayer and the sacraments, there are many
other inner and outer practices that shape the mystical life.

12

<!-- pagebreak -->

## Page 7

THE ESSENTIAL WRITINGS OF CHRISTIAN MYSTICISM
8.

THE WAY OF THE PILGRIM

The invocation of the name of Jesus according to the for-
mula "Lord Jesus Christ have mercy on me a sinner" â€” has
played a central role in the spiritual life.

12

<!-- pagebreak -->

## Page 8

THE ESSENTIAL WRITINGS OF CHRISTIAN MYSTICISM

This mod-
ernized text continues the selec-
tion and retains the same reading flow.

12

<!-- pagebreak -->

## Page 9

ACKNOWLEDGMENTS

Permissions and notes for later editions.
"""


REGRESSION_MARKDOWN = """## Page 7

CONTENTS

PART TWO
ASPECTS OF MYSTICAL CONSCIOUSNESS

SECTION 6: LIVING THE TRINITY
INTRODUCTION 191
1. AUGUSTINE, ON THE TRINITY 193
2. WILLIAM OF SAINT-THIERRY, THE MIRROR OF FAITH 197

<!-- pagebreak -->

## Page 8

3. MECHTHILD OF MAGDEBURG, THE FLOWING LIGHT OF THE GODHEAD 202
4. GREGORY PALAMAS, THE ONE HUNDRED AND FIFTY CHAPTERS 208
5. JOHN OF THE CROSS, THE LIVING FLAME OF LOVE 213

SECTION 7: ENCOUNTERING CHRIST
INTRODUCTION 221
1. BERNARD OF CLAIRVAUX, SERMONS ON THE SONG OF SONGS 74 222
2. FRANCIS OF ASSISI AND THE STIGMATA 225
3. HENRY SUSO, THE CLOCK OF WISDOM 231

<!-- pagebreak -->

## Page 43

AUGUSTINE OF HIPPO
SERMON ON PSALM 41 (VULGATE)

Augustine of Hippo was the dominant theological figure in Western Christianity.

2. Let then our “understanding” be roused: and if the psalm be sung to us, let us follow it with our “understanding.” Run to the brooks; long for the water-brooks. What is meant by “like a deer”? Let there be no sloth in your running.

<!-- pagebreak -->

## Page 44

“As the deer longs for the water-brooks, so my soul longs for You, O God” (Ps 41:1).

2. Let then our “understanding” be roused: and if the psalm be sung to us, let us follow it with our “understanding.” Run to the brooks; long for the water-brooks. What is meant by “like a deer”? Let there be no sloth in your running.
"""


class MarkdownCleanupTests(unittest.TestCase):
    def test_cleanup_restructures_markdown_and_drops_ocr_apology_pages(self) -> None:
        document = clean_markdown_document(
            SAMPLE_MARKDOWN,
            manifest_data={"title": "Manifest Title", "publisher": "Manifest Press"},
            overrides={"title": "Override Title", "publisher": "Override Press", "language": "en"},
            source_name="sample.md",
        )

        cleaned_markdown = render_clean_markdown(document)

        self.assertEqual(document.metadata.title, "Override Title")
        self.assertEqual(document.metadata.publisher, "Override Press")
        self.assertEqual(document.metadata.editor, "Bernard McGinn")
        self.assertNotIn("## Page", cleaned_markdown)
        self.assertNotIn("too blurry and low-resolution", cleaned_markdown.lower())
        self.assertIn("© 2006", cleaned_markdown)
        self.assertIn("—", cleaned_markdown)
        self.assertIn("modernized text continues the selection", cleaned_markdown.lower())
        self.assertIn("<!-- source_page: 7 -->", cleaned_markdown)
        self.assertEqual(document.frontmatter[0].title, "The Essential Writings Of Christian Mysticism")
        self.assertEqual(document.frontmatter[1].title, "Copyright")
        self.assertEqual(document.frontmatter[2].title, "Contents")
        self.assertEqual(document.body_sections[0].title, "Part One: Foundations Of Mystical Practice")
        self.assertEqual(document.body_sections[1].title, "Section Four: Inner And Outer Practices")
        self.assertEqual(document.body_sections[2].title, "8. The Way Of The Pilgrim")
        self.assertEqual(document.backmatter[0].title, "Acknowledgments")
        dropped_pages = [entry.source_page for entry in document.page_map if entry.dropped]
        self.assertIn(2, dropped_pages)

    def test_epub_rebuild_uses_semantic_nav_and_metadata(self) -> None:
        document = clean_markdown_document(
            SAMPLE_MARKDOWN,
            manifest_data={"title": "Manifest Title", "publisher": "Manifest Press"},
            overrides={"title": "Publisher Style", "publisher": "Unit Test Press", "language": "en"},
            source_name="sample.md",
        )

        epub_bytes = build_epub_from_document(document, str(uuid4()))

        with tempfile.TemporaryDirectory() as temp_dir:
            epub_path = Path(temp_dir) / "book.epub"
            epub_path.write_bytes(epub_bytes)

            with zipfile.ZipFile(epub_path) as archive:
                nav = archive.read("EPUB/nav.xhtml").decode("utf-8")
                opf = archive.read("EPUB/content.opf").decode("utf-8")

        self.assertIn("Part One: Foundations Of Mystical Practice", nav)
        self.assertIn("8. The Way Of The Pilgrim", nav)
        self.assertNotIn(">Section 1<", nav)
        self.assertIn("Publisher Style", opf)
        self.assertIn("Unit Test Press", opf)

    def test_cleanup_does_not_promote_contents_continuations_or_long_numbered_prose(self) -> None:
        document = clean_markdown_document(
            REGRESSION_MARKDOWN,
            manifest_data={"title": "Regression Book"},
            overrides={"language": "en"},
            source_name="regression.md",
        )

        cleaned_markdown = render_clean_markdown(document)
        section_titles = [section.title for section in document.body_sections]
        contents_sections = [section for section in document.frontmatter if section.title == "Contents"]

        self.assertEqual(document.frontmatter[0].title, "Contents")
        self.assertEqual(len(contents_sections), 1)
        self.assertEqual(contents_sections[0].source_pages, [7, 8])
        self.assertEqual(document.page_map[1].classification, "contents")
        self.assertNotIn(
            "Section 7: Introduction 221 1. Bernard Of Clairvaux, Sermons On The Song Of Songs 74 222 2. Francis Of Assisi And The Stigmata 225",
            section_titles,
        )
        self.assertNotIn(
            "### 2. Let then our “understanding” be roused:",
            cleaned_markdown,
        )
        self.assertNotIn(
            "## Section 7: Introduction 221 1. Bernard Of Clairvaux, Sermons On The Song Of Songs 74 222 2. Francis Of Assisi And The Stigmata 225",
            cleaned_markdown,
        )
        self.assertIn("2. Let then our “understanding” be roused:", cleaned_markdown)

    def test_script_writes_clean_outputs(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        script_path = repo_root / "scripts" / "rebuild_from_markdown.py"

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            markdown_path = temp_path / "sample.md"
            manifest_path = temp_path / "sample.json"
            markdown_path.write_text(SAMPLE_MARKDOWN, encoding="utf-8")
            manifest_path.write_text(json.dumps({"title": "Manifest Title"}), encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(script_path),
                    "--markdown",
                    str(markdown_path),
                    "--manifest",
                    str(manifest_path),
                    "--title",
                    "CLI Override",
                ],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, msg=result.stderr or result.stdout)
            self.assertTrue((temp_path / "sample.clean.md").exists())
            self.assertTrue((temp_path / "sample.clean.json").exists())
            self.assertTrue((temp_path / "sample.clean.epub").exists())

            clean_markdown = (temp_path / "sample.clean.md").read_text(encoding="utf-8")
            clean_manifest = json.loads((temp_path / "sample.clean.json").read_text(encoding="utf-8"))

        self.assertIn("# The Essential Writings Of Christian Mysticism", clean_markdown)
        self.assertEqual(clean_manifest["metadata"]["title"], "CLI Override")
        self.assertEqual(clean_manifest["clean_markdown_path"], str(temp_path / "sample.clean.md"))
        self.assertEqual(clean_manifest["source_markdown_path"], str(markdown_path))
        self.assertEqual(clean_manifest["cleanup_summary"]["body_section_count"], 3)


if __name__ == "__main__":
    unittest.main()
