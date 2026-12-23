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

const existingNavigation = document.querySelector(".editorSwitcher");
if (existingNavigation) {
  const navigation = document.createElement("nav");
  navigation.id = "editorSwitcher";
  navigation.className = "editorSwitcher";
  navigation.setAttribute("aria-label", "Editor navigation");

  const currentPath = window.location.pathname.toLowerCase();
  for (const editor of editors) {
    const link = document.createElement("a");
    link.className = "switchBtn";
    link.href = editor.href;
    link.textContent = editor.label;

    if (editor.href === currentPath) {
      link.classList.add("active");
      link.setAttribute("aria-current", "page");
    }

    navigation.append(link);
  }

  existingNavigation.replaceWith(navigation);
}
