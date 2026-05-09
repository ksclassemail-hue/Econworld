import streamlit as st
import pandas as pd
import sqlite3
import qrcode
import cv2
import numpy as np
from PIL import Image
import io
import datetime

# --- PAGE CONFIGURATION ---
st.set_page_config(page_title="MacroEcon Sim", page_icon="📈", layout="wide")

# --- DATABASE SETUP (Local SQLite for Prototype) ---
def init_db():
    conn = sqlite3.connect('macro_sim.db', check_same_thread=False)
    c = conn.cursor()
    
    # Users Table
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (email TEXT PRIMARY KEY, role TEXT, balance REAL, bank_id TEXT)''')
    
    # Banks Table
    c.execute('''CREATE TABLE IF NOT EXISTS banks
                 (bank_id TEXT PRIMARY KEY, deposits REAL, reserves REAL, available_to_lend REAL, deposit_rate REAL, lend_rate REAL)''')
    
    # Transactions Table
    c.execute('''CREATE TABLE IF NOT EXISTS transactions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT, receiver TEXT, amount REAL, timestamp TEXT, type TEXT)''')
    
    # Central Bank (Admin) Account
    c.execute("INSERT OR IGNORE INTO users VALUES ('admin@sim.com', 'Admin', 0, 'Central')")
    
    conn.commit()
    conn.close()

init_db()

def get_db_connection():
    return sqlite3.connect('macro_sim.db', check_same_thread=False)

# --- AUTHENTICATION (Simulated Google Auth for testing) ---
# Note: For real Google Auth, use streamlit_google_auth library.
def login():
    st.markdown("<h1 style='text-align: center;'>🏦 MacroEconomics Simulator</h1>", unsafe_allow_html=True)
    st.markdown("<h4 style='text-align: center;'>Sign in with your Google Email</h4>", unsafe_allow_html=True)
    
    # Simulated Login Input
    email = st.text_input("Google Email Address")
    role = st.selectbox("Select Your Role", ["Consumer", "Producer", "Bank", "Administrator"])
    
    if st.button("Login with Google 🚀"):
        if email:
            st.session_state['logged_in'] = True
            st.session_state['email'] = email
            st.session_state['role'] = role
            
            # Register user if new
            conn = get_db_connection()
            c = conn.cursor()
            c.execute("SELECT * FROM users WHERE email=?", (email,))
            if not c.fetchone():
                initial_balance = 1000 if role in ["Consumer", "Producer"] else 0
                c.execute("INSERT INTO users VALUES (?, ?, ?, ?)", (email, role, initial_balance, "None"))
                if role == "Bank":
                    c.execute("INSERT INTO banks VALUES (?, 0, 0, 0, 5.0, 10.0)", (email,))
            conn.commit()
            conn.close()
            st.rerun()

# --- QR CODE LOGIC ---
def generate_qr(email):
    qr = qrcode.QRCode(box_size=4, border=4)
    qr.add_data(email)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def scan_qr(image_data):
    # Convert uploaded image to OpenCV format
    img = Image.open(image_data)
    img_array = np.array(img.convert('RGB'))
    img_cv = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
    
    detector = cv2.QRCodeDetector()
    data, bbox, _ = detector.detectAndDecode(img_cv)
    return data

# --- DASHBOARDS ---
def admin_dashboard():
    st.header("👑 Central Bank / Administrator Dashboard")
    conn = get_db_connection()
    
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("All Users")
        users_df = pd.read_sql_query("SELECT * FROM users", conn)
        st.dataframe(users_df, use_container_width=True)
        
    with col2:
        st.subheader("All Banks")
        banks_df = pd.read_sql_query("SELECT * FROM banks", conn)
        st.dataframe(banks_df, use_container_width=True)

    st.subheader("Global Transactions")
    tx_df = pd.read_sql_query("SELECT * FROM transactions ORDER BY timestamp DESC", conn)
    st.dataframe(tx_df, use_container_width=True)
    
    st.subheader("Admin Override Tools")
    user_to_assign = st.selectbox("Select User", users_df['email'].tolist())
    bank_to_assign = st.selectbox("Assign to Bank", banks_df['bank_id'].tolist())
    if st.button("Force Assign Bank"):
        c = conn.cursor()
        c.execute("UPDATE users SET bank_id=? WHERE email=?", (bank_to_assign, user_to_assign))
        conn.commit()
        st.success(f"Assigned {user_to_assign} to {bank_to_assign}")

def bank_dashboard(email):
    st.header(f"🏦 Bank Dashboard: {email}")
    conn = get_db_connection()
    bank_data = pd.read_sql_query(f"SELECT * FROM banks WHERE bank_id='{email}'", conn)
    
    if not bank_data.empty:
        col1, col2, col3 = st.columns(3)
        col1.metric("Total Deposits", f"${bank_data['deposits'].iloc[0]:.2f}")
        col2.metric("Central Bank Reserves (10%)", f"${bank_data['reserves'].iloc[0]:.2f}")
        col3.metric("Available to Lend", f"${bank_data['available_to_lend'].iloc[0]:.2f}")
        
        st.subheader("Issue a Loan")
        users_df = pd.read_sql_query("SELECT email FROM users WHERE role IN ('Consumer', 'Producer')", conn)
        loan_receiver = st.selectbox("Select Borrower", users_df['email'].tolist())
        loan_amount = st.number_input("Loan Amount", min_value=0.0)
        
        if st.button("Approve Loan"):
            if loan_amount <= bank_data['available_to_lend'].iloc[0]:
                c = conn.cursor()
                # Deduct from available, add to user
                c.execute("UPDATE banks SET available_to_lend = available_to_lend - ? WHERE bank_id=?", (loan_amount, email))
                c.execute("UPDATE users SET balance = balance + ? WHERE email=?", (loan_amount, loan_receiver))
                # Log transaction
                timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                c.execute("INSERT INTO transactions (sender, receiver, amount, timestamp, type) VALUES (?, ?, ?, ?, ?)",
                          (email, loan_receiver, loan_amount, timestamp, "Loan"))
                conn.commit()
                st.success("Loan Approved!")
                st.rerun()
            else:
                st.error("Insufficient lending funds!")

def user_dashboard(email, role):
    st.header(f"🧑‍💼 {role} Dashboard")
    conn = get_db_connection()
    c = conn.cursor()
    
    c.execute("SELECT balance, bank_id FROM users WHERE email=?", (email,))
    user_data = c.fetchone()
    balance = user_data[0]
    my_bank = user_data[1]
    
    col1, col2 = st.columns([1, 2])
    with col1:
        st.metric("Wallet Balance", f"${balance:.2f}")
        st.write("**Your QR Code to Receive Money:**")
        st.image(generate_qr(email), width=150)
        
    with col2:
        st.subheader("💸 Send Money / Transact")
        
        tab1, tab2 = st.tabs(["Scan QR", "Manual Select"])
        receiver = None
        
        with tab1:
            camera_img = st.camera_input("Scan Receiver's QR Code")
            if camera_img:
                scanned_email = scan_qr(camera_img)
                if scanned_email:
                    st.success(f"Scanned: {scanned_email}")
                    receiver = scanned_email
                else:
                    st.error("Could not read QR code. Please try again or use Manual Select.")
                    
        with tab2:
            all_users = pd.read_sql_query("SELECT email FROM users WHERE email != ?", conn, params=(email,))
            manual_receiver = st.selectbox("Select Receiver", [""] + all_users['email'].tolist())
            if manual_receiver:
                receiver = manual_receiver
                
        amount = st.number_input("Amount to Transfer", min_value=0.0)
        tx_type = st.selectbox("Transaction Type", ["P2P Exchange", "Bank Deposit"])
        
        if st.button("Confirm Transfer") and receiver and amount > 0:
            if amount <= balance:
                if tx_type == "Bank Deposit":
                    # Fractional Reserve Logic
                    reserve = amount * 0.10
                    lendable = amount * 0.90
                    c.execute("UPDATE banks SET deposits = deposits + ?, reserves = reserves + ?, available_to_lend = available_to_lend + ? WHERE bank_id=?", 
                              (amount, reserve, lendable, receiver))
                    c.execute("UPDATE users SET balance = balance + ? WHERE email='admin@sim.com'", (reserve,)) # Central Bank gets reserve
                else:
                    # Normal P2P
                    c.execute("UPDATE users SET balance = balance + ? WHERE email=?", (amount, receiver))
                
                c.execute("UPDATE users SET balance = balance - ? WHERE email=?", (amount, email))
                
                # Log
                timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                c.execute("INSERT INTO transactions (sender, receiver, amount, timestamp, type) VALUES (?, ?, ?, ?, ?)",
                          (email, receiver, amount, timestamp, tx_type))
                conn.commit()
                st.success("Transaction Successful!")
                st.rerun()
            else:
                st.error("Insufficient Balance!")

# --- MAIN APP LOGIC ---
if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False

if not st.session_state['logged_in']:
    login()
else:
    st.sidebar.markdown(f"**Logged in as:** {st.session_state['email']}")
    st.sidebar.markdown(f"**Role:** {st.session_state['role']}")
    if st.sidebar.button("Logout"):
        st.session_state.clear()
        st.rerun()
        
    role = st.session_state['role']
    email = st.session_state['email']
    
    if role == "Administrator":
        admin_dashboard()
    elif role == "Bank":
        bank_dashboard(email)
    else:
        user_dashboard(email, role)