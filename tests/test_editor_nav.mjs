import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import test from "node:test";
import { runInNewContext } from "node:vm";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const editors = [
  { href: "/texture47-editor.html", label: "Texture47 Editor" },
  { href: "/atlas-editor.html", label: "Block Editor" },
  { href: "/seed-editor.html", label: "Seed Editor" },
  { href: "/splice-editor.html", label: "Splice Editor" },
  { href: "/weather-editor.html", label: "Weather Editor" },
  { href: "/event-editor.html", label: "Event Editor" },
  { href: "/news-editor.html", label: "News Editor" },
  { href: "/sound-editor.html", label: "Sound Editor" },
  { href: "/item-manager.html", label: "Item Manager" },
  { href: "/store-editor.html", label: "Store Editor" },
  { href: "/world-editor.html", label: "World Editor" },
  { href: "/user-editor.html", label: "User Editor" },
];
const editorFiles = editors.map(({ href }) => href.slice(1));

class TestElement {
  constructor(tagName) {
    this.tagName = tagName;
    this.children = [];
    this.attributes = {};
    this.classes = new Set();
    this.classList = {
      add: (value) => this.classes.add(value),
      contains: (value) => this.classes.has(value),
    };
  }

  set className(value) {
    this.classes = new Set(value.split(/\s+/).filter(Boolean));
  }

  append(element) {
    this.children.push(element);
  }

  setAttribute(name, value) {
    this.attributes[name] = value;
  }

  replaceWith(element) {
    this.replacement = element;
  }
}

function renderNavigation(pathname) {
  const existingNavigation = new TestElement("div");
  const document = {
    querySelector: (selector) => selector === ".editorSwitcher" ? existingNavigation : null,
    createElement: (tagName) => new TestElement(tagName),
  };
  const source = readFileSync(resolve(root, "public/editor-nav.js"), "utf8");
  runInNewContext(source, { document, window: { location: { pathname } } });
  return existingNavigation.replacement;
}

test("all editor pages load the shared navigation assets", () => {
  for (const file of editorFiles) {
    const html = readFileSync(resolve(root, "public", file), "utf8");
    assert.match(html, /href="\/styles\/editor-nav\.css\?v=1"/, file);
    assert.match(html, /src="\/editor-nav\.js\?v=1"/, file);
    assert.match(html, /class="editorSwitcher"/, file);
  }
});

test("shared navigation includes every editor and marks only the current page", () => {
  for (const editor of editors) {
    const navigation = renderNavigation(editor.href);
    assert.equal(navigation.tagName, "nav");
    assert.equal(navigation.id, "editorSwitcher");
    assert.deepEqual(
      navigation.children.map(({ href, textContent }) => ({ href, textContent })),
      editors.map(({ href, label }) => ({ href, textContent: label })),
    );
    assert.deepEqual(
      navigation.children
        .filter((link) => link.classList.contains("active"))
        .map((link) => link.href),
      [editor.href],
    );
    assert.equal(
      navigation.children.find((link) => link.classList.contains("active")).attributes["aria-current"],
      "page",
    );
  }
});
