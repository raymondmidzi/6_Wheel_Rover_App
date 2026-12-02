import time
import pandas as pd
import requests
import streamlit as st

st.set_page_config(
    page_title="Underground ROV Control & Telemetry",
    page_icon="🤖",
    layout="wide",
)

# ==========================================
# SESSION STATE DEFAULTS
# ==========================================
if "esp32_base_url" not in st.session_state:
    st.session_state.esp32_base_url = "http://192.168.4.1"
if "command_token" not in st.session_state:
    st.session_state.command_token = "987654321"
if "active_motion" not in st.session_state:
    st.session_state.active_motion = "STOP"
if "last_lease_send" not in st.session_state:
    st.session_state.last_lease_send = 0.0
if "last_status_msg" not in st.session_state:
    st.session_state.last_status_msg = "Ready"
if "history" not in st.session_state:
    st.session_state.history = []


def normalize_base_url(url: str) -> str:
    return url.strip().rstrip("/")


def send_command(cmd: str) -> tuple[bool, str]:
    base_url = normalize_base_url(st.session_state.esp32_base_url)
    token = st.session_state.command_token.strip()
    url = f"{base_url}/api/v1/command"

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    payload = {
        "command": cmd,
        "token": token,
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=2.0)
        if resp.status_code == 200:
            data = resp.json()
            motion = data.get("motion", cmd)
            estop = data.get("estop", False)
            msg = f"OK -> Motion: {motion} | E-Stop: {'LATCHED' if estop else 'OFF'}"
            st.session_state.last_status_msg = msg
            return True, msg
        msg = f"HTTP {resp.status_code}: {resp.text.strip()}"
        st.session_state.last_status_msg = msg
        return False, msg
    except requests.RequestException as exc:
        msg = f"Command failed: {exc}"
        st.session_state.last_status_msg = msg
        return False, msg


def fetch_telemetry() -> tuple[dict | None, str]:
    base_url = normalize_base_url(st.session_state.esp32_base_url)
    url = f"{base_url}/api/v1/telemetry"
    try:
        resp = requests.get(url, timeout=2.0)
        resp.raise_for_status()
        return resp.json(), "Telemetry updated"
    except requests.RequestException as exc:
        return None, f"Telemetry error: {exc}"


def raw_to_pct(raw_val: int | float | None) -> float:
    if raw_val is None:
        return 0.0
    return round((float(raw_val) / 4095.0) * 100.0, 1)


def raw_to_volts(raw_val: int | float | None) -> float:
    if raw_val is None:
        return 0.0
    return round((float(raw_val) / 4095.0) * 3.3, 2)


# ==========================================
# SIDEBAR: CONNECTION & POLLING SETTINGS
# ==========================================
st.sidebar.title("ROV Connection")
st.session_state.esp32_base_url = st.sidebar.text_input(
    "ESP32 Base URL (e.g. http://192.168.1.50)",
    value=st.session_state.esp32_base_url,
)
st.session_state.command_token = st.sidebar.text_input(
    "ROV command token",
    value=st.session_state.command_token,
    type="password",
)

auto_poll = st.sidebar.checkbox("Auto-refresh telemetry", value=True)
poll_interval = st.sidebar.slider("Poll interval (seconds)", min_value=0.5, max_value=10.0, value=2.0, step=0.5)
lease_keepalive = st.sidebar.checkbox(
    "Auto-renew motion lease (600 ms)",
    value=True,
    help="Re-sends active FORWARD/REVERSE/LEFT/RIGHT command before the ESP32 1200 ms lease expires.",
)

if st.sidebar.button("Fetch Telemetry Now", use_container_width=True):
    data, status_txt = fetch_telemetry()
    st.session_state.last_status_msg = status_txt
    if data:
        gas = data.get("gas", {})
        env = data.get("environment", {})
        st.session_state.history.append({
            "timestamp": time.strftime("%H:%M:%S"),
            "mq2": gas.get("mq2", {}).get("value"),
            "mq6": gas.get("mq6", {}).get("value"),
            "mq135": gas.get("mq135", {}).get("value"),
            "temp_c": env.get("temperature_c", {}).get("value"),
            "humidity_pct": env.get("humidity_pct", {}).get("value"),
        })
        st.session_state.history = st.session_state.history[-100:]

# ==========================================
# TOP HEADER & MOTION CONTROLS
# ==========================================
st.title("Underground ROV Control & Sensor Telemetry")

ctrl_col, status_col = st.columns([1.2, 1.0])

with ctrl_col:
    st.subheader("Drive Controls")

    row1_l, row1_c, row1_r = st.columns(3)
    with row1_c:
        if st.button("⬆️ Forward (W)", use_container_width=True):
            st.session_state.active_motion = "FORWARD"
            st.session_state.last_lease_send = time.time()
            send_command("FORWARD")

    row2_l, row2_c, row2_r = st.columns(3)
    with row2_l:
        if st.button("⬅️ Left (A)", use_container_width=True):
            st.session_state.active_motion = "LEFT"
            st.session_state.last_lease_send = time.time()
            send_command("LEFT")
    with row2_c:
        if st.button("⏹️ Stop (S)", use_container_width=True):
            st.session_state.active_motion = "STOP"
            send_command("STOP")
    with row2_r:
        if st.button("➡️ Right (D)", use_container_width=True):
            st.session_state.active_motion = "RIGHT"
            st.session_state.last_lease_send = time.time()
            send_command("RIGHT")

    row3_l, row3_c, row3_r = st.columns(3)
    with row3_c:
        if st.button("⬇️ Reverse (X)", use_container_width=True):
            st.session_state.active_motion = "REVERSE"
            st.session_state.last_lease_send = time.time()
            send_command("REVERSE")

    st.divider()
    estop_col1, estop_col2 = st.columns(2)
    with estop_col1:
        if st.button("🛑 E-STOP (E)", type="primary", use_container_width=True):
            st.session_state.active_motion = "STOP"
            send_command("ESTOP")
    with estop_col2:
        if st.button("🔓 Clear E-Stop", use_container_width=True):
            st.session_state.active_motion = "STOP"
            send_command("CLEAR_ESTOP")

# Renew lease if a motion command is active
if (
    lease_keepalive
    and st.session_state.active_motion in {"FORWARD", "REVERSE", "LEFT", "RIGHT"}
    and (time.time() - st.session_state.last_lease_send) >= 0.6
):
    st.session_state.last_lease_send = time.time()
    send_command(st.session_state.active_motion)

telemetry, telem_msg = fetch_telemetry()
if telemetry:
    gas = telemetry.get("gas", {})
    env = telemetry.get("environment", {})
    wifi = telemetry.get("wifi", {})
    st.session_state.history.append({
        "timestamp": time.strftime("%H:%M:%S"),
        "mq2": gas.get("mq2", {}).get("value"),
        "mq6": gas.get("mq6", {}).get("value"),
        "mq135": gas.get("mq135", {}).get("value"),
        "temp_c": env.get("temperature_c", {}).get("value"),
        "humidity_pct": env.get("humidity_pct", {}).get("value"),
    })
    st.session_state.history = st.session_state.history[-100:]
else:
    st.session_state.last_status_msg = telem_msg

with status_col:
    st.subheader("ROV Status")
    st.info(st.session_state.last_status_msg)
    if telemetry:
        st.write(f"**Device:** `{telemetry.get('device', 'esp32-rov')}`")
        st.write(f"**Firmware Motion:** `{telemetry.get('motion', 'UNKNOWN')}`")
        st.write(f"**E-Stop Latched:** `{telemetry.get('estop', False)}`")
        st.write(
            f"**Wi-Fi:** `{'Connected' if wifi.get('connected') else 'Disconnected'}` "
            f"| IP: `{wifi.get('ip', '0.0.0.0')}` | RSSI: `{wifi.get('rssi', 0)} dBm`"
        )
        st.write(f"**Uptime:** `{telemetry.get('uptime_ms', 0) / 1000:.1f} s`")
    else:
        st.warning("No telemetry received yet. Verify ESP32 IP address and Wi-Fi network.")

# ==========================================
# SENSOR DISPLAYS (MQ-2, MQ-6, MQ-135, DHT22)
# ==========================================
st.divider()
st.subheader("Gas & Environment Sensors")

if telemetry:
    gas = telemetry.get("gas", {})
    env = telemetry.get("environment", {})

    mq2_raw = gas.get("mq2", {}).get("value")
    mq6_raw = gas.get("mq6", {}).get("value")
    mq135_raw = gas.get("mq135", {}).get("value")
    temp_c = env.get("temperature_c", {}).get("value")
    hum_pct = env.get("humidity_pct", {}).get("value")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("MQ-2 (GPIO 33)", f"{mq2_raw} raw", f"{raw_to_pct(mq2_raw)}% | {raw_to_volts(mq2_raw)} V")
    m2.metric("MQ-6 (GPIO 34)", f"{mq6_raw} raw", f"{raw_to_pct(mq6_raw)}% | {raw_to_volts(mq6_raw)} V")
    m3.metric("MQ-135 (GPIO 35)", f"{mq135_raw} raw", f"{raw_to_pct(mq135_raw)}% | {raw_to_volts(mq135_raw)} V")
    m4.metric("DHT22 Temp (GPIO 32)", f"{temp_c:.1f} °C" if temp_c is not None else "Fault")
    m5.metric("DHT22 Humidity", f"{hum_pct:.1f} %" if hum_pct is not None else "Fault")

    # History charts
    if st.session_state.history:
        df = pd.DataFrame(st.session_state.history).set_index("timestamp")
        chart_l, chart_r = st.columns(2)
        with chart_l:
            st.markdown("**Gas Sensors (Raw ADC 0–4095)**")
            st.line_chart(df[["mq2", "mq6", "mq135"]])
        with chart_r:
            st.markdown("**Environment (DHT22)**")
            st.line_chart(df[["temp_c", "humidity_pct"]])

# ==========================================
# AUTO-REFRESH LOOP
# ==========================================
if auto_poll:
    time.sleep(poll_interval)
    st.rerun()