"""앱의 공통 CSS와 장식용 HTML을 제공합니다."""

import streamlit as st


def inject_styles(weather_effect=None):
    """공통 스타일과 헤더, 필요한 경우 날씨 배경을 한 번 삽입합니다."""
    particles = ""
    if weather_effect in {"비", "눈"}:
        particle_html = []
        for index in range(42):
            left = (index * 37) % 100
            delay = (index * 7) % 19
            if weather_effect == "비":
                duration = 9 + (index * 3) % 7
                style = f"left:{left}%;animation-delay:-{delay}s;animation-duration:{duration}s"
                particle_class = "weather-particle weather-rain"
            else:
                duration = 18 + (index * 5) % 13
                size = 7 + index % 2
                style = (
                    f"left:{left}%;width:{size}px;height:{size}px;"
                    f"animation-delay:-{delay}s;animation-duration:{duration}s"
                )
                particle_class = "weather-particle weather-snow"
            particle_html.append(
                f'<span class="{particle_class}" style="{style}"></span>'
            )
        particles = (
            '<div class="weather-particle-layer" aria-hidden="true">'
            f'{"".join(particle_html)}</div>'
        )

    st.markdown(
        """
        <style>
        :root {
            --color-bg: #FBFDFF;
            --color-primary: #17324D;
            --color-muted: #56718B;
            --color-gradient-start: #FFFFFF;
            --color-gradient-mid: #F4F9FE;
            --color-gradient-end: #EEF6FD;
            --color-orb-one: rgba(76, 139, 197, 0.16);
            --color-orb-two: rgba(88, 153, 211, 0.13);
            --color-orb-three: rgba(120, 169, 211, 0.12);
            --color-header-bg: rgba(255, 255, 255, 0.78);
            --color-glass-fade: rgba(255, 255, 255, 0);
            --color-rain-drop: rgba(70, 135, 180, 0.55);
            --color-snowflake: rgba(132, 164, 190, 0.4);
            --glass-bg: rgba(255, 255, 255, 0.38);
            --glass-highlight: rgba(255, 255, 255, 0.22);
            --glass-border: rgba(255, 255, 255, 0.7);
            --shadow-card: 0 18px 48px rgba(21, 94, 154, 0.08);
            --shadow-header: 0 8px 24px rgba(21, 94, 154, 0.08);
            --shadow-snowflake: 0 0 2px rgba(102, 139, 169, 0.18);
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
        .app-common-header {
            position: fixed;
            top: 3rem;
            left: 0;
            right: 0;
            z-index: 999;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            padding: 0.85rem 4vw;
            color: var(--color-primary);
            background: var(--color-header-bg);
            -webkit-backdrop-filter: blur(16px) saturate(140%);
            backdrop-filter: blur(16px) saturate(140%);
            box-shadow: var(--shadow-header);
        }
        .app-header-brand { font-weight: 700; }
        .app-header-source { color: var(--color-muted); font-size: 0.78rem; }
        .app-header-spacer { height: 4.2rem; }
        .page-title { margin: 0.2rem 0 0.4rem; font-size: 1.85rem; line-height: 1.35; color: var(--color-primary); }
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
        .weather-particle-layer { position: fixed; inset: 0; overflow: hidden; pointer-events: none; z-index: -1; }
        .weather-particle { position: absolute; top: -12vh; display: block; pointer-events: none; }
        .weather-rain { width: 2px; height: 20px; background: var(--color-rain-drop); animation-name: weather-rain-fall; animation-timing-function: linear; animation-iteration-count: infinite; }
        .weather-snow { border-radius: var(--radius-particle); background: var(--color-snowflake); box-shadow: var(--shadow-snowflake); animation-name: weather-snow-fall; animation-timing-function: linear; animation-iteration-count: infinite; }
        @keyframes weather-rain-fall { 0% { transform: translateY(-12vh); opacity: 0; } 12% { opacity: .55; } 100% { transform: translateY(112vh) translateX(-2vw); opacity: 0; } }
        @keyframes weather-snow-fall { 0% { transform: translateY(-8vh) translateX(0); opacity: 0; } 12% { opacity: .48; } 50% { transform: translateY(52vh) translateX(2vw); } 100% { transform: translateY(112vh) translateX(-1vw) rotate(180deg); opacity: 0; } }
        @media (prefers-reduced-motion: reduce) { .weather-particle { animation: none !important; display: none !important; } }
        @media (max-width: 640px) {
            .app-common-header { padding: 0.75rem 1rem; }
            .app-header-source { max-width: 45%; text-align: right; }
        }
        </style>
        <div class="app-common-header"><span class="app-header-brand">🏙️ 서울 나들이 타이밍</span>
        <span class="app-header-source">서울 열린데이터광장 실시간 도시데이터</span></div>
        <div class="app-header-spacer"></div>
        """ + particles,
        unsafe_allow_html=True,
    )


def weather_banner_html(theme, icon, label):
    """날씨에 맞는 공통 클래스를 사용해 배너 HTML을 반환합니다."""
    theme_class = {"비": "rain", "눈": "snow", "흐림": "cloud", "맑음": "clear"}.get(theme, "clear")
    return f'<div class="weather-banner weather-banner-{theme_class}">{icon} {label}</div>'
