"""Real-browser smoke tests for the RaheB Human public website and safe preview.

These tests exercise the existing FastAPI application with an isolated temporary
SQLite database. They do not use production credentials or external AI actions.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


class WebsiteBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory(prefix="raheb-web-test-")
        cls.port_socket = socket.socket()
        cls.port_socket.bind(("127.0.0.1", 0))
        cls.port = cls.port_socket.getsockname()[1]
        cls.port_socket.close()
        env = os.environ.copy()
        env["RAHEB_DB_PATH"] = str(Path(cls.temp_dir.name) / "browser-tests.sqlite3")
        env["RAHEB_SESSION_PEPPER"] = "isolated-browser-test-pepper-not-production"
        env["RAHEB_COOKIE_SECURE"] = "0"
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        cls.server = subprocess.Popen(
            [
                sys.executable, "-m", "uvicorn", "raheb_human.api.app:app",
                "--host", "127.0.0.1", "--port", str(cls.port), "--log-level", "warning",
            ],
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if cls.server.poll() is not None:
                output = cls.server.stdout.read() if cls.server.stdout else ""
                raise RuntimeError(f"Test server exited before startup:\n{output}")
            try:
                with urllib.request.urlopen(cls.base_url + "/api/health", timeout=2) as response:
                    if response.status == 200:
                        break
            except (OSError, urllib.error.URLError):
                time.sleep(0.25)
        else:
            cls.server.terminate()
            raise RuntimeError("Test server did not become healthy within 30 seconds")

        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "browser"):
            cls.browser.close()
        if hasattr(cls, "playwright"):
            cls.playwright.stop()
        if hasattr(cls, "server") and cls.server.poll() is None:
            cls.server.terminate()
            try:
                cls.server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                cls.server.kill()
        if hasattr(cls, "temp_dir"):
            cls.temp_dir.cleanup()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1440, "height": 1000})
        self.page = self.context.new_page()
        self.page_errors = []
        self.page.on("pageerror", lambda error: self.page_errors.append(str(error)))

    def tearDown(self):
        self.context.close()

    def test_homepage_content_navigation_and_local_targets(self):
        response = self.page.goto(self.base_url + "/", wait_until="domcontentloaded")
        self.assertEqual(response.status, 200)
        self.assertIn("RaheB Human", self.page.title())
        heading = " ".join(self.page.locator("h1").inner_text().split())
        self.assertIn("Your professional AI.", heading)
        self.assertIn("Your ownership.", heading)
        self.assertIn("Your authority.", heading)
        self.assertTrue(self.page.get_by_role("link", name="Explore your representative").count())
        missing = self.page.locator("a[href^='#']").evaluate_all(
            "(links) => links.map(a => a.getAttribute('href')).filter(h => h.length > 1 && !document.getElementById(h.slice(1)))"
        )
        self.assertEqual(missing, [], f"Broken in-page navigation targets: {missing}")
        image_data = self.page.locator("img").evaluate_all(
            "(images) => images.map(img => ({src: img.currentSrc || img.src, alt: img.alt, complete: img.complete, width: img.naturalWidth}))"
        )
        self.assertTrue(image_data, "Homepage should include its brand and workplace imagery")
        self.assertTrue(all(item["alt"].strip() for item in image_data), f"Images missing alt text: {image_data}")
        self.assertFalse(self.page_errors, f"Browser JavaScript errors: {self.page_errors}")

    def test_professional_academy_and_language_switcher(self):
        response = self.page.goto(self.base_url + "/", wait_until="domcontentloaded")
        self.assertEqual(response.status, 200)
        self.assertTrue(self.page.locator("#academy").is_visible())
        self.assertTrue(self.page.get_by_text("THE RAHEB HUMAN PROFESSIONAL ACADEMY").count())
        picker = self.page.locator("#site-language")
        self.assertTrue(picker.is_visible())

        expected = {
            "en": ("AI literacy for your profession", "ltr"),
            "fr": ("Culture de l’IA dans votre métier", "ltr"),
            "es": ("Alfabetización en IA para tu profesión", "ltr"),
            "pt": ("Literacia em IA para a sua profissão", "ltr"),
            "ja": ("職種に応じたAIリテラシー", "ltr"),
            "ar": ("الثقافة الرقمية للذكاء الاصطناعي في مهنتك", "rtl"),
        }
        for language, (phrase, direction) in expected.items():
            picker.select_option(language)
            self.assertEqual(self.page.locator("html").get_attribute("lang"), language)
            self.assertEqual(self.page.locator("html").get_attribute("dir"), direction)
            self.assertIn(phrase, self.page.locator("#academy").inner_text())
        picker.select_option("ar")
        self.page.reload(wait_until="domcontentloaded")
        self.assertEqual(self.page.locator("html").get_attribute("lang"), "ar")
        self.assertEqual(self.page.locator("html").get_attribute("dir"), "rtl")
        picker.select_option("en")
        self.assertIn("AI literacy for your profession", self.page.locator("#academy").inner_text())
        self.assertFalse(self.page_errors, f"Browser JavaScript errors: {self.page_errors}")

    def test_full_site_localization_for_about_courses_and_partners(self):
        response = self.page.goto(self.base_url + "/", wait_until="domcontentloaded")
        self.assertEqual(response.status, 200)
        picker = self.page.locator("#site-language")
        expected = {
            "en": {
                "about": "Make professional AI ownership practical.",
                "courses": "AI Foundations for Everyone",
                "partners": "Employers and industry",
                "nav": "About us",
                "direction": "ltr",
            },
            "fr": {
                "about": "Rendre concrète la propriété de son IA professionnelle.",
                "courses": "Les fondamentaux de l’IA pour tous",
                "partners": "Employeurs et entreprises",
                "nav": "À propos",
                "direction": "ltr",
            },
            "es": {
                "about": "Hacer realidad la propiedad de la IA profesional.",
                "courses": "Fundamentos de IA para todos",
                "partners": "Empleadores e industria",
                "nav": "Quiénes somos",
                "direction": "ltr",
            },
            "pt": {
                "about": "Tornar prática a propriedade da IA profissional.",
                "courses": "Fundamentos de IA para todos",
                "partners": "Empregadores e indústria",
                "nav": "Sobre nós",
                "direction": "ltr",
            },
            "ja": {
                "about": "専門職AIの所有を現実的なものにする。",
                "courses": "すべての人のためのAI基礎",
                "partners": "雇用主・産業界",
                "nav": "RaheB Humanについて",
                "direction": "ltr",
            },
            "ar": {
                "about": "جعل امتلاك ممثل ذكاء اصطناعي مهني أمراً عملياً.",
                "courses": "أساسيات الذكاء الاصطناعي للجميع",
                "partners": "أصحاب العمل والقطاع الصناعي",
                "nav": "من نحن",
                "direction": "rtl",
            },
        }
        for language, phrases in expected.items():
            picker.select_option(language)
            self.assertEqual(self.page.locator("html").get_attribute("lang"), language)
            self.assertEqual(self.page.locator("html").get_attribute("dir"), phrases["direction"])
            self.assertIn(phrases["about"], self.page.locator("#about").inner_text())
            self.assertIn(phrases["courses"], self.page.locator("#courses").inner_text())
            self.assertIn(phrases["partners"], self.page.locator("#partners").inner_text())
            self.assertIn(phrases["nav"], self.page.locator("nav[aria-label='Main navigation']").inner_text())
            self.assertFalse(self.page_errors, f"Browser JavaScript errors in {language}: {self.page_errors}")
        picker.select_option("en")
        self.assertIn("Our commitment to workers", self.page.locator("#partners").inner_text())

    def test_about_courses_credentials_and_partner_content(self):
        response = self.page.goto(self.base_url + "/", wait_until="domcontentloaded")
        self.assertEqual(response.status, 200)
        expected_sections = ["about", "why-raheb", "academy", "courses", "partners"]
        for section_id in expected_sections:
            self.assertTrue(self.page.locator(f"#{section_id}").count(), f"Missing section #{section_id}")
        self.assertIn("We help people bring their professional experience into the AI era", self.page.locator("#about").inner_text())
        self.assertIn("Carry your capability with you", self.page.locator("#why-raheb").inner_text())
        self.assertIn("AI Foundations for Everyone", self.page.locator("#courses").inner_text())
        self.assertIn("Human-in-the-Loop Oversight", self.page.locator("#courses").inner_text())
        self.assertIn("not claiming external accreditation", self.page.locator("#courses").inner_text())
        self.assertIn("Universities and training providers", self.page.locator("#partners").inner_text())
        self.assertIn("We do not promise that AI will never change a job", self.page.locator("#partners").inner_text())
        course_cards = self.page.locator("#courses .course-grid article")
        self.assertEqual(course_cards.count(), 6)
        for code in ["RH-101", "RH-201", "RH-301", "RH-401", "RH-501", "RH-601"]:
            self.assertIn(code, self.page.locator("#courses").inner_text())
        self.assertIn("Course status:", self.page.locator("#courses").inner_text())
        self.assertIn("not yet open", self.page.locator("#courses").inner_text())
        missing = self.page.locator("a[href^='#']").evaluate_all(
            "(links) => links.map(a => a.getAttribute('href')).filter(h => h.length > 1 && !document.getElementById(h.slice(1)))"
        )
        self.assertEqual(missing, [], f"Broken in-page navigation targets: {missing}")
        self.assertFalse(self.page_errors, f"Browser JavaScript errors: {self.page_errors}")

    def test_workplace_photography_loads(self):
        self.page.goto(self.base_url + "/", wait_until="domcontentloaded")
        photos = self.page.locator("img[src^='https://images.unsplash.com']")
        self.assertGreaterEqual(photos.count(), 3, "Expected the three workplace photographs")
        failures = []
        for index in range(photos.count()):
            photo = photos.nth(index)
            photo.scroll_into_view_if_needed()
            try:
                self.page.wait_for_function(
                    "(img) => img.complete",
                    arg=photo.element_handle(),
                    timeout=20000,
                )
            except Exception as error:
                failures.append(f"{photo.get_attribute('src')}: {error}")
                continue
            dimensions = photo.evaluate("(img) => ({width: img.naturalWidth, height: img.naturalHeight})")
            if dimensions["width"] < 1 or dimensions["height"] < 1:
                failures.append(f"{photo.get_attribute('src')}: loaded with dimensions {dimensions}")
        self.assertEqual(failures, [], "One or more workplace photos failed to load")

    def test_mobile_navigation_opens_and_closes(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.page.goto(self.base_url + "/", wait_until="domcontentloaded")
        menu = self.page.get_by_role("button", name="Open navigation")
        self.assertTrue(menu.is_visible())
        self.assertEqual(menu.get_attribute("aria-expanded"), "false")
        menu.click()
        self.assertEqual(menu.get_attribute("aria-expanded"), "true")
        self.assertTrue(self.page.get_by_role("navigation", name="Main navigation").is_visible())
        self.page.get_by_role("navigation", name="Main navigation").get_by_role("link", name="How it works").click()
        self.assertEqual(menu.get_attribute("aria-expanded"), "false")

    def test_workspace_route_and_public_safety_gates(self):
        config_response = self.page.request.get(self.base_url + "/api/public-config")
        self.assertEqual(config_response.status, 200)
        config = config_response.json()
        self.assertFalse(config["account_creation_enabled"])
        self.assertFalse(config["personal_data_upload_enabled"])
        self.assertFalse(config["external_actions_enabled"])

        response = self.page.goto(self.base_url + "/app", wait_until="domcontentloaded")
        self.assertEqual(response.status, 200)
        self.assertTrue(self.page.get_by_role("heading", name="Meet your representative.").count())
        self.assertTrue(self.page.get_by_text("SAFE PREVIEW MODE").count())
        self.assertTrue(self.page.locator("#visual-attestation").count())
        self.assertFalse(self.page_errors, f"Workspace JavaScript errors: {self.page_errors}")


    def test_workspace_discloses_server_storage_and_allows_explicit_demo_deletion(self):
        self.page.on("dialog", lambda dialog: dialog.accept())
        self.page.goto(self.base_url + "/app", wait_until="domcontentloaded")
        self.page.get_by_text("Temporary demo records you submit are stored server-side.").wait_for()
        end_button = self.page.get_by_role("button", name="End preview and delete synthetic data")
        self.assertTrue(end_button.is_visible())
        self.page.get_by_text("Temporary synthetic-only session active", exact=False).wait_for()
        end_button.click()
        self.page.get_by_text("Preview ended. Start a new preview", exact=False).wait_for()
        self.page.get_by_text("Temporary synthetic records were deleted.", exact=False).wait_for()
        self.assertTrue(self.page.locator("#create-rep").is_disabled())


if __name__ == "__main__":
    unittest.main(verbosity=2)
