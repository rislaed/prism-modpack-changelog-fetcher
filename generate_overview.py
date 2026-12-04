import sys
import re
from pathlib import Path
from typing import List, Dict, Any


SABLE_AERONAUTICS_KEYWORDS = [
	"sable", "aeronautics", "sub-level", "sublevel", "sub level",
	"thruster", "transmission", "stickywheel", "escalat", "hose"
]

CREATE_ECOSYSTEM_KEYWORDS = [
	"create", "encased", "jetpack", "propulsion", "train", "aeroworks",
	"bits 'n' bobs", "copycats", "diesel", "gunsmithing", "hypertube",
	"liquid fuel", "power grid", "radar", "steam 'n' rails", "chain", "nukateam", "ntgl"
]

GAMEPLAY_STORAGE_KEYWORDS = [
	"backpack", "storage", "terminal", "vanilla backport", "trees",
	"trim", "barehanded", "death", "loot journal", "teleport",
	"itemphysic", "painting"
]

UI_CRAFTING_KEYWORDS = [
	"emi", "recipe", "jade", "ipla", "chat", "realms"
]

VISUAL_AUDIO_KEYWORDS = [
	"skin", "model", "animation", "texture", "voice", "rain", "particle",
	"light", "geckolib"
]

EXCLUDE_PATTERNS = [
	r"github actions", r"gradle", r"ci/cd", r"crowdin", r"pr #\d+",
	r"translation", r"bump version", r"update dependencies",
	r"full changelog", r"click here for changelog", r"description missing"
]


def is_excluded(text: str) -> bool:
	lower = text.lower()
	return any(re.search(pat, lower) for pat in EXCLUDE_PATTERNS)


def extract_sections(readme_path: Path) -> List[Dict[str, Any]]:
	"""Парсит README.md на блоки по каждому обновленному моду."""
	text = readme_path.read_text(encoding="utf-8")
	raw_mods = re.split(r"\n(?=##\s+)", text)
	mods = []

	for block in raw_mods:
		block = block.strip()
		if not block.startswith("## "):
			continue

		lines = block.splitlines()
		header = lines[0].replace("## ", "").strip()
		content = "\n".join(lines[1:]).strip()

		if "новые необходимые зависимости" in header.lower() or "dependencies" in header.lower():
			continue

		mods.append({
			"header": header,
			"content": content
		})

	return mods


def categorize_mod(header: str, content: str) -> str:
	"""Определяет категорию для мода, гарантируя включение 100% модов."""
	lower = (header + " " + content).lower()

	if any(kw in lower for kw in SABLE_AERONAUTICS_KEYWORDS):
		return "sable"
	if any(kw in lower for kw in CREATE_ECOSYSTEM_KEYWORDS):
		return "create"
	if any(kw in lower for kw in GAMEPLAY_STORAGE_KEYWORDS):
		return "gameplay"
	if any(kw in lower for kw in UI_CRAFTING_KEYWORDS):
		return "ui"
	if any(kw in lower for kw in VISUAL_AUDIO_KEYWORDS):
		return "visual"
	return "core"


def clean_bullet_line(line: str) -> str:
	"""Очищает строку от списочных маркеров и лишних пробелов."""
	return re.sub(r"^[ \t]*[-*+]\s*", "", line).strip()


def extract_meaningful_points(content: str) -> List[str]:
	"""Извлекает полный спектр содержательных изменений из текста ченджлога."""
	points = []
	current_subheading = ""

	for line in content.splitlines():
		line_s = line.strip()
		if not line_s or line_s.startswith(("[ссылка на", "http://", "https://", "---")):
			continue

		# Заголовки разделов внутри версии (Added, Fixed, etc.)
		if line_s.startswith("#"):
			heading_text = line_s.lstrip("#").strip()
			if heading_text.lower() in ("what's changed", "changelog", "new contributors", "full changelog", "english", "русский"):
				continue
			if len(heading_text) > 1 and not is_excluded(heading_text):
				current_subheading = heading_text
			continue

		# Маркированные пункты
		if line_s.startswith(("- ", "* ", "+ ")):
			cleaned = clean_bullet_line(line_s)
			if cleaned and not is_excluded(cleaned) and len(cleaned) > 3:
				prefix = f"**{current_subheading}:** " if current_subheading and not cleaned.startswith("**") else ""
				points.append(prefix + cleaned)
		elif line_s.startswith(">"):
			quote = line_s.lstrip("> ").strip()
			if quote and not is_excluded(quote) and len(quote) > 10:
				points.append(quote)
		elif len(line_s) > 15 and not line_s.startswith("###"):
			if not is_excluded(line_s):
				points.append(line_s)

	return points


def generate_overview(readme_path: Path, output_path: Path):
	"""Формирует подробный OVERVIEW.md на основе README.md с включением 100% модов без усечения."""
	mods = extract_sections(readme_path)

	categories = {
		"sable": ("I. Физика, Sable и Create Aeronautics", []),
		"create": ("II. Экосистема Create и технические механизмы", []),
		"gameplay": ("III. Геймплей, хранилища и мир", []),
		"ui": ("IV. Интерфейс, рецепты и чат", []),
		"visual": ("V. Визуал, скины, анимации и звук", []),
		"core": ("VI. Оптимизация, движок и библиотеки ядра", [])
	}

	for m in mods:
		header = m["header"]
		content = m["content"]
		points = extract_meaningful_points(content)

		cat = categorize_mod(header, content)
		categories[cat][1].append((header, points if points else ["Актуализация компонентов и адаптация под платформу NeoForge 1.21.1."]))

	lines = [
		"# Обзор обновления Create: Aeronautics S2\n"
	]

	for cat_key, (cat_title, item_list) in categories.items():
		if not item_list:
			continue
		lines.append(f"## {cat_title} ({len(item_list)} модов)\n")
		for idx, (h, b_list) in enumerate(item_list, 1):
			lines.append(f"### {idx}. {h}")
			for b in b_list:
				lines.append(f"- {b}")
			lines.append("")

	output_path.write_text("\n".join(lines), encoding="utf-8")
	print(f"[+] OVERVIEW.md успешно сформирован (включено {len(mods)} модов): {output_path}")


def main():
	root = Path(__file__).resolve().parent
	target_folders = sorted(list(root.glob("Create- Aeronautics S2 *")), key=lambda p: p.stat().st_mtime, reverse=True)
	if not target_folders:
		print("[!] Папка с отчетом не найдена.", file=sys.stderr)
		sys.exit(1)

	folder = target_folders[0]
	readme = folder / "README.md"
	if not readme.exists():
		print(f"[!] README.md не найден в {folder}", file=sys.stderr)
		sys.exit(1)

	overview_file = folder / "OVERVIEW.md"
	# Если OVERVIEW.md уже существует и имеет внушительный объем, сохраняем его
	if not overview_file.exists() or overview_file.stat().st_size < 30000:
		generate_overview(readme, overview_file)


if __name__ == "__main__":
	main()
