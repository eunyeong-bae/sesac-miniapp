"""앱의 공통 CSS와 푸터를 제공합니다."""

import random
import time

import streamlit as st


def inject_styles():
    """공통 CSS를 한 번 삽입합니다."""
    st.markdown(
        """
        <style>
        :root {
            --color-bg: #FBFDFF;
            --color-primary: #17324D;
            --color-muted: #405D78;
            --color-gradient-start: #FFFFFF;
            --color-gradient-mid: #F4F9FE;
            --color-gradient-end: #EEF6FD;
            --color-orb-one: rgba(76, 139, 197, 0.16);
            --color-orb-two: rgba(88, 153, 211, 0.13);
            --color-orb-three: rgba(120, 169, 211, 0.12);
            --color-glass-fade: rgba(255, 255, 255, 0);
            /* 비 테마 배경이 밝으므로 빗줄기는 진한 색을 씁니다. */
            --color-rain-back: rgba(74, 111, 145, 0.75);
            --color-rain-front: rgba(45, 85, 125, 0.9);
            --color-rain-veil: rgba(112, 120, 128, 0.02);
            --color-snowflake: rgba(255, 255, 255, 0.9);
            --glass-bg: rgba(255, 255, 255, 0.38);
            --glass-highlight: rgba(255, 255, 255, 0.22);
            --glass-border: rgba(255, 255, 255, 0.7);
            --shadow-card: 0 18px 48px rgba(21, 94, 154, 0.08);
            --shadow-snowflake: 0 0 2px rgba(54, 79, 99, 0.62), 0 0 6px rgba(54, 79, 99, 0.34);
            --shadow-source-badge: 0 3px 12px rgba(21, 94, 154, 0.06);
            --radius-card: 18px;
            --radius-banner: 0.6rem;
            --radius-particle: 50%;
            --weather-rain-bg: #EAF4FF;
            --weather-rain-fg: #173B63;
            --weather-snow-bg: #EFF5FB;
            --weather-snow-fg: #243B53;
            --weather-cloud-bg: #F1F3F5;
            --weather-cloud-fg: #343A40;
            --weather-clear-bg: #FFF6D9;
            --weather-clear-fg: #594300;
        }
        [data-testid="stApp"] {
            background-color: var(--color-bg);
            background-image:
                radial-gradient(ellipse at 78% 24%, var(--color-orb-one) 0%, transparent 28%),
                radial-gradient(ellipse at 18% 70%, var(--color-orb-two) 0%, transparent 30%),
                radial-gradient(ellipse at 52% 100%, var(--color-orb-three) 0%, transparent 32%),
                linear-gradient(180deg, var(--color-gradient-start) 0%, var(--color-gradient-mid) 54%, var(--color-gradient-end) 100%);
            transition: background-color 0.6s ease, background-image 0.6s ease;
        }
        /* 넓은 화면에서 본문이 가로로 길어지지 않게 가운데로 모읍니다. 좌우 여백을 포함한 너비입니다. */
        [data-testid="stMainBlockContainer"],
        [data-testid="stBottomBlockContainer"] {
            box-sizing: border-box;
            max-width: 1120px;
            margin-inline: auto;
        }
        [class*="st-key-glass-"] {
            background-color: var(--glass-bg);
            background-image: linear-gradient(180deg, var(--glass-highlight) 0%, var(--color-glass-fade) 72%);
            -webkit-backdrop-filter: blur(16px) saturate(145%);
            backdrop-filter: blur(16px) saturate(145%);
            border: 1px solid var(--glass-border);
            border-radius: var(--radius-card);
            box-shadow: var(--shadow-card);
            color: var(--color-primary);
        }
        [class*="st-key-glass-compare-place-"] { padding: 1rem 1.25rem; }
        /* 펼침 메뉴를 다른 카드처럼 보이게 하고, 누르는 줄을 제목 크기로 키웁니다. */
        .st-key-glass-route details { border: none; background: transparent; }
        .st-key-glass-route summary { padding: 1rem 1.25rem; }
        .st-key-glass-route summary p { font-size: 1.1rem; }
        [data-testid="stSidebar"] {
            background-color: var(--glass-bg);
            -webkit-backdrop-filter: blur(16px) saturate(145%);
            backdrop-filter: blur(16px) saturate(145%);
            border-right: 1px solid var(--glass-border);
            box-shadow: 6px 0 24px rgba(21, 94, 154, 0.08);
        }
        .weather-banner {
            padding: 0.75rem 1rem;
            border-radius: var(--radius-banner);
            font-weight: 600;
            line-height: 1.4;
            margin-bottom: 0.75rem;
        }
        .weather-banner-rain { background: var(--weather-rain-bg); color: var(--weather-rain-fg); }
        .weather-banner-snow { background: var(--weather-snow-bg); color: var(--weather-snow-fg); }
        .weather-banner-cloud { background: var(--weather-cloud-bg); color: var(--weather-cloud-fg); }
        .weather-banner-clear { background: var(--weather-clear-bg); color: var(--weather-clear-fg); }
        .weather-rain-veil { position: fixed; inset: 0; background: var(--color-rain-veil); pointer-events: none; z-index: 0; }
        .weather-snow-veil { position: fixed; inset: 0; background: var(--color-rain-veil); pointer-events: none; z-index: 0; }
        .weather-particle-layer { position: fixed; inset: 0; overflow: hidden; pointer-events: none; z-index: 0; }
        .weather-particle-layer-back { z-index: 1; }
        .weather-particle-layer-front { z-index: 2; }
        .weather-particle { position: absolute; top: -12vh; display: block; pointer-events: none; }
        .weather-rain-back { background: linear-gradient(to bottom, transparent 0%, var(--color-rain-back) 100%); animation-name: weather-rain-fall-back; animation-timing-function: linear; animation-iteration-count: infinite; }
        .weather-rain-front { background: linear-gradient(to bottom, transparent 0%, var(--color-rain-front) 100%); animation-name: weather-rain-fall-front; animation-timing-function: linear; animation-iteration-count: infinite; }
        .weather-snow { box-sizing: border-box; border: 1px solid rgba(65, 89, 110, 0.28); border-radius: var(--radius-particle); background: var(--color-snowflake); box-shadow: var(--shadow-snowflake); animation-name: weather-snow-fall; animation-timing-function: linear; animation-iteration-count: infinite; }
        @keyframes weather-rain-fall-back { 0% { transform: translateY(-12vh) translateX(0) rotate(var(--rain-angle)); opacity: 0; } 12% { opacity: var(--particle-opacity); } 100% { transform: translateY(112vh) translateX(-2vw) rotate(var(--rain-angle)); opacity: 0; } }
        @keyframes weather-rain-fall-front { 0% { transform: translateY(-12vh) translateX(0) rotate(var(--rain-angle)); opacity: 0; } 12% { opacity: var(--particle-opacity); } 100% { transform: translateY(112vh) translateX(-2vw) rotate(var(--rain-angle)); opacity: 0; } }
        @keyframes weather-snow-fall { 0% { transform: translateY(-8vh) translateX(0); opacity: 0; } 12% { opacity: .52; } 25% { transform: translateY(20vh) translateX(1vw); } 50% { transform: translateY(52vh) translateX(-1vw); } 75% { transform: translateY(80vh) translateX(1vw); } 100% { transform: translateY(112vh) translateX(0) rotate(180deg); opacity: 0; } }
        @media (prefers-reduced-motion: reduce) {
            .weather-particle { animation: none !important; display: none !important; }
            .weather-snow { display: block !important; top: var(--snow-static-top); opacity: 0.52; }
        }
        .source-badge {
            width: fit-content;
            max-width: 100%;
            margin: 1rem 0 0 auto;
            padding: 0.45rem 0.75rem;
            border: 1px solid var(--glass-border);
            border-radius: var(--radius-card);
            background: var(--glass-bg);
            box-shadow: var(--shadow-source-badge);
            color: var(--color-muted);
            font-size: 0.72rem;
            line-height: 1.35;
        }
        /* 모바일 대화에서는 아이콘을 글 위로 올려 답변과 카드가 화면 폭을 다 쓰게 합니다. */
        @media (max-width: 640px) {
            [data-testid="stChatMessage"] { flex-direction: column; padding-inline: 0.5rem; }
            [data-testid="stChatMessageContent"] { width: 100%; }
        }
        /* 사이드바를 여닫아도 맞도록 창이 아닌 본문 너비를 기준으로 배치합니다. */
        [class*="st-key-row-"] { container-type: inline-size; }
        @container (max-width: 760px) {
            [class*="st-key-row-metrics"] [data-testid="stHorizontalBlock"],
            .st-key-row-detail [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
            [class*="st-key-row-metrics"] [data-testid="stColumn"] {
                flex: 1 1 calc(50% - 1rem) !important;
                min-width: calc(50% - 1rem) !important;
            }
            .st-key-row-detail [data-testid="stColumn"] {
                flex: 1 1 100% !important;
                min-width: 100% !important;
            }
        }
        @container (max-width: 600px) {
            .st-key-row-title [data-testid="stHorizontalBlock"],
            .st-key-row-upcoming [data-testid="stHorizontalBlock"],
            [class*="st-key-row-access"] [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
            .st-key-row-title [data-testid="stColumn"],
            .st-key-row-upcoming [data-testid="stColumn"],
            [class*="st-key-row-access"] [data-testid="stColumn"] {
                flex: 1 1 100% !important;
                min-width: 100% !important;
            }
            [class*="st-key-row-metrics"] [data-testid="stMetricValue"] { font-size: 1.6rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def close_sidebar_on_mobile():
    """사이드바가 본문을 덮는 너비(768px 이하)에서만 열린 사이드바를 닫습니다."""
    # Streamlit에는 사이드바를 닫는 Python API가 없어 기본 닫기 버튼을 누릅니다.
    # 이 버튼은 사이드바가 열려 있을 때만 있으므로, 닫힌 사이드바를 다시 열지 않습니다.
    # 내용이 같으면 Streamlit이 스크립트를 다시 실행하지 않아, 호출마다 다른 값을 넣습니다.
    st.html(
        f"""
        <script>
        // {time.time_ns()}
        if (window.innerWidth <= 768) {{
            document.querySelector('[data-testid="stSidebarCollapseButton"] button')?.click();
        }}
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def apply_weather_background(theme):
    """날씨별 배경 CSS 변수만 재정의합니다."""
    palettes = {
        "흐림": {
            "--color-bg": "#F4F7FA",
            "--color-gradient-start": "#F8FAFC",
            "--color-gradient-mid": "#EDF2F6",
            "--color-gradient-end": "#E7EEF3",
            "--color-orb-one": "rgba(102, 126, 145, 0.10)",
            "--color-orb-two": "rgba(120, 143, 160, 0.08)",
            "--color-orb-three": "rgba(94, 119, 140, 0.09)",
        },
        "비": {
            "--color-bg": "#EDF2F6",
            "--color-gradient-start": "#F0F4F7",
            "--color-gradient-mid": "#E1E8EE",
            "--color-gradient-end": "#D8E2EA",
            "--color-orb-one": "rgba(91, 117, 139, 0.13)",
            "--color-orb-two": "rgba(77, 105, 128, 0.10)",
            "--color-orb-three": "rgba(112, 137, 157, 0.12)",
        },
        "눈": {
            "--color-bg": "#F0F5FA",
            "--color-gradient-start": "#F3F7FB",
            "--color-gradient-mid": "#E4EDF5",
            "--color-gradient-end": "#D7E3EF",
            "--color-orb-one": "rgba(90, 123, 152, 0.13)",
            "--color-orb-two": "rgba(114, 143, 169, 0.10)",
            "--color-orb-three": "rgba(73, 108, 139, 0.12)",
        },
    }
    palette = palettes.get(theme)
    if palette is None:
        return

    variables = ";".join(f"{name}:{value}" for name, value in palette.items())
    st.markdown(f"<style>:root{{{variables}}}</style>", unsafe_allow_html=True)


def render_weather_layer(theme):
    """결과의 날씨 테마에 맞춰 비·눈 입자 레이어를 그립니다."""
    if theme not in {"비", "눈"}:
        return

    rng = random.Random(20261210)
    if theme == "비":
        back_particles = []
        front_particles = []
        for index in range(50):
            left = rng.uniform(0, 100)
            length = rng.randint(25, 50)
            delay = rng.uniform(0, 12)
            angle = rng.uniform(8, 14)
            if index % 2 == 0:
                duration = rng.uniform(1.4, 1.8)
                opacity = rng.uniform(0.3, 0.4)
                particle_class = "weather-particle weather-rain-back"
                particles = back_particles
            else:
                duration = rng.uniform(1.0, 1.4)
                opacity = rng.uniform(0.4, 0.5)
                particle_class = "weather-particle weather-rain-front"
                particles = front_particles
            style = (
                f"left:{left:.2f}%;width:1px;height:{length}px;"
                f"animation-delay:-{delay:.2f}s;animation-duration:{duration:.2f}s;"
                f"--particle-opacity:{opacity:.2f};--rain-angle:{angle:.1f}deg"
            )
            particles.append(f'<span class="{particle_class}" style="{style}"></span>')

        layer_html = (
            '<div class="weather-rain-veil" aria-hidden="true"></div>'
            '<div class="weather-particle-layer weather-particle-layer-back" aria-hidden="true">'
            f'{"".join(back_particles)}</div>'
            '<div class="weather-particle-layer weather-particle-layer-front" aria-hidden="true">'
            f'{"".join(front_particles)}</div>'
        )
    else:
        particle_html = []
        for _ in range(40):
            left = rng.uniform(0, 100)
            delay = rng.uniform(0, 12)
            duration = rng.uniform(6, 12)
            size = rng.randint(6, 12)
            style = (
                f"left:{left:.2f}%;width:{size}px;height:{size}px;"
                f"animation-delay:-{delay:.2f}s;animation-duration:{duration:.2f}s;"
                f"--snow-static-top:{left:.2f}vh"
            )
            particle_html.append(
                f'<span class="weather-particle weather-snow" style="{style}"></span>'
            )
        layer_html = (
            '<div class="weather-snow-veil" aria-hidden="true"></div>'
            '<div class="weather-particle-layer" aria-hidden="true">'
            f'{"".join(particle_html)}</div>'
        )

    st.markdown(
        layer_html,
        unsafe_allow_html=True,
    )


def weather_banner_html(theme, icon, label):
    """날씨에 맞는 공통 클래스를 사용해 배너 HTML을 반환합니다."""
    theme_class = {"비": "rain", "눈": "snow", "흐림": "cloud", "맑음": "clear"}.get(theme, "clear")
    return f'<div class="weather-banner weather-banner-{theme_class}">{icon} {label}</div>'


def render_source_badge():
    """본문 끝에 출처 배지를 표시합니다."""
    st.markdown(
        '<div class="source-badge">데이터 출처: 서울 열린데이터광장 실시간 도시데이터</div>',
        unsafe_allow_html=True,
    )
