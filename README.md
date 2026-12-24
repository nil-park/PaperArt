# PaperArt — Modular Paper Keycap Clicker Generator

순수 Python 표준 라이브러리만으로 A4 1:1 종이 키캡 클리커 전개도를 생성하는 프로젝트입니다. 치수·접합부 기하학과 디자인 프리셋 데이터를 분리해서, 새 변형(variation)은 Python 코드 없이 JSON 파일 하나로 추가할 수 있습니다.

## 디렉터리 구조

- `specs/clicker_1x4.json`: 기본 `1u` 표준 키보드 크기(`18×18×15mm`, A4 1장 컴팩트 레이아웃)
- `specs/clicker_1x4_large.json`: 대형(`26×26×22mm`, A4 2장 레이아웃)
- `presets/example_classic.json`: 공개용 범용 컬러 예시 프리셋 (`ABCD`)
- `presets/local/`: Git에서 제외되는 로컬 전용 프리셋과 저작권·상표권 민감 에셋(`.gitignore`)
- `src/paperart/spec.py`: JSON 스펙 dataclass 로드
- `src/paperart/svg.py`: mm 단위 SVG 기본 요소 빌더
- `src/paperart/geometry.py`: 베이스(모서리 12개 완봉), 바람개비 탭 키캡, 지그재그 스프링 전개도와 4방향 회전 변환
- `src/paperart/validate.py`: 자기 교차, 탭 겹침, 구멍 유격, 1장/2장 부품 무겹침, 스프링 압축 두께, A4 여백 자동 검증
- `src/paperart/layout.py`: 스펙 크기에 따른 A4 가로 1장/2장 자동 조판, 가로·세로 축척 확인 자, 범례, 조립 안내
- `src/paperart/render.py`: 인쇄용 HTML 생성 및 Edge headless PDF/PNG 변환
- `src/paperart/printer.py`, `scripts/print_images.ps1`: `Samsung SL-C510W` 1:1 직인쇄(하드 마진 보정)
- `src/paperart/designs/base.py`: `DesignSkin` / `BaseSkin` 인터페이스와 `pixel_grid()` 헬퍼
- `src/paperart/designs/assets.py`: 범용 SVG 페인터(`solid`, `shaded`, `brick`, `circle_letter`, `image`)
- `src/paperart/designs/preset.py`: JSON 프리셋 전용 범용 로더(`PresetSkin`, 선택적 `asset_pack` 지원)
- `src/paperart/designs/poc_blank.py`: 그림 없는 기본 선 PoC 스킨
- `tests/test_geometry.py`: 기하학·위상·3D 접기·프리셋 계약 자동 테스트
- `build.py`: 생성·검증·직인쇄 CLI 진입점

## 실행 방법

```powershell
# 사용 가능한 스킨, 프리셋, 로컬 번들 변형 목록
python build.py --list

# 기본 PoC 도안 생성 (1u, A4 1장)
python build.py poc_blank --pdf --png

# 공개 예시 프리셋 생성
python build.py example_classic --pdf --png

# 로컬 번들 변형을 지정해 바로 인쇄 (예: presets/local/<bundle>/manifest.json)
python build.py <bundle>/<variant> --print

# 여러 대상을 한 번에 PDF/PNG 생성
python build.py <bundle>/orange <bundle>/teal --pdf --png

# 대형(26mm, A4 2장) 스펙으로 생성
python build.py --spec specs/clicker_1x4_large.json example_classic --pdf --png

# 자동 검증 테스트
python -m unittest discover -s tests -v
```

## 색상 manifest와 아이콘 번들 추가 방법

변형마다 Python 코드를 쓰지 않고 `presets/local/<bundle>/` (Git 제외) 또는 `presets/<bundle>/` (공개 가능)에 다음 파일을 둡니다.

```text
presets/local/<bundle>/
├─ manifest.json      # defaults(공통 style, spring) + variants(orange, teal 등)
└─ icons/
   └─ badge.svg       # 투명 배경 SVG ({{color}} 같은 자리표시자 지원)
```

```json
{
  "bundle": "mybundle",
  "defaults": {
    "style": { "show_guides_on_art": false, "bleed_mm": 1.0 },
    "spring": { "A": { "type": "solid", "color": "#9b44b5" }, "B": { "type": "solid", "color": "#ab57c4" } }
  },
  "variants": {
    "orange": {
      "title": "Orange 4-Key",
      "base": { "top": { "type": "solid", "color": "#e87e29" } },
      "keycaps": [
        { "top": { "type": "icon", "bg_color": "#ffffff", "path": "icons/badge.svg", "tokens": { "color": "#e87e29" } },
          "wall": { "type": "solid", "color": "#cf691b" } }
      ]
    }
  }
}
```

- 기본 지원 `type`: `solid`, `shaded`, `brick`, `circle_letter`, `icon`, `image`
- 주의: `presets/local/`은 Git에 추적되지 않으므로 `git clean -fdx` 실행 시 삭제됩니다. 별도로 백업해 두세요.
- 기존 `presets/example_classic.json`처럼 단일 `.json` 프리셋도 계속 지원됩니다.

## 인쇄 주의사항

- `build.py --print`는 드라이버 회전 버그를 피하려고 A4 세로 고정 + 소프트웨어 90° 회전 + 하드 마진 보정으로 1:1 출력합니다.
- 출력 후 도안의 **가로·세로 `50mm` 축척 확인 자**를 실제 자로 재서 일치하는지 확인하세요.
