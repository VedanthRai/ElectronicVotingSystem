import streamlit as st
import mysql.connector
from mysql.connector import Error
import random
from datetime import datetime, date
import hashlib
import re
import pandas as pd

# Session State Initialization
if 'logged_in' not in st.session_state:
    st.session_state.logged_in = False
if 'otp_generated' not in st.session_state:
    st.session_state.otp_generated = False
if 'otp_verified' not in st.session_state:
    st.session_state.otp_verified = False
if 'current_voter_id' not in st.session_state:
    st.session_state.current_voter_id = None
if 'current_voter_district_id' not in st.session_state:
    st.session_state.current_voter_district_id = None
if 'current_voter_name' not in st.session_state:
    st.session_state.current_voter_name = None
if 'generated_otp_value' not in st.session_state:
    st.session_state.generated_otp_value = None
if 'admin_logged_in' not in st.session_state:
    st.session_state.admin_logged_in = False

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def validate_aadhaar(aadhaar):
    return aadhaar.isdigit() and len(aadhaar) == 12

def validate_email(email):
    if not email:
        return True
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def validate_voter_id(voter_id):
    return 8 <= len(voter_id) <= 12 and re.match(r'^[A-Za-z0-9]+$', voter_id)

def validate_password_strength(password):
    if len(password) < 8:
        return False, "Password must be at least 8 characters long"
    if not re.search(r'[A-Z]', password):
        return False, "Password must contain at least one uppercase letter"
    if not re.search(r'[a-z]', password):
        return False, "Password must contain at least one lowercase letter"
    if not re.search(r'\d', password):
        return False, "Password must contain at least one number"
    return True, "Password is strong"

def connect_db():
    try:
        return mysql.connector.connect(
            host="localhost",
            user="root",
            password="mallikarai",
            database="voting"
        )
    except Error as e:
        st.error(f"Database connection failed: {e}")
        return None

def calculate_age(born_date):
    if born_date is None:
        return 0
    today = date.today()
    return today.year - born_date.year - ((today.month, today.day) < (born_date.month, born_date.day))

def get_districts():
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT district_id, name, total_voters FROM districts ORDER BY name")
        districts = cursor.fetchall()
        conn.close()
        return districts
    return []

def get_parties():
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT party_id, name, total_candidates, total_votes FROM parties ORDER BY name")
        parties = cursor.fetchall()
        conn.close()
        return parties
    return []

def authenticate_admin(username, password):
    return username == "admin" and password == "admin123"

def register_voter(name, aadhaar, voter_id, password, dob, email, district_id):
    conn = connect_db()
    if conn:
        cursor = conn.cursor()
        
        if not validate_aadhaar(aadhaar):
            st.error("Invalid Aadhaar number format. Must be 12 digits.")
            conn.close()
            return False
            
        if not validate_voter_id(voter_id):
            st.error("Invalid Voter ID format. Must be 8-12 alphanumeric characters.")
            conn.close()
            return False
            
        if not validate_email(email):
            st.error("Invalid email format.")
            conn.close()
            return False
        
        is_strong, message = validate_password_strength(password)
        if not is_strong:
            st.error(message)
            conn.close()
            return False
        
        cursor.execute("SELECT * FROM voters WHERE aadhaar = %s OR voter_id = %s", (aadhaar, voter_id))
        if cursor.fetchone():
            st.error("Aadhaar number or Voter ID already registered.")
            conn.close()
            return False
        
        age = calculate_age(dob)
        if age < 18:
            st.error("Voter must be at least 18 years old to register.")
            conn.close()
            return False
        
        hashed_password = hash_password(password)
        
        try:
            cursor.execute(
                "INSERT INTO voters (voter_id, aadhaar, password, name, dob, email, district_id) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (voter_id, aadhaar, hashed_password, name, dob, email, district_id)
            )
            conn.commit()
            st.success("Voter registered successfully! Please login.")
            conn.close()
            return True
        except Error as e:
            st.error(f"Registration failed: {e}")
            conn.close()
            return False
    return False

def authenticate_voter(aadhaar, voter_id, password):
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        hashed_password = hash_password(password)
        query = "SELECT voter_id, name, district_id, has_voted FROM voters WHERE aadhaar=%s AND voter_id=%s AND password=%s"
        cursor.execute(query, (aadhaar, voter_id, hashed_password))
        voter = cursor.fetchone()
        conn.close()
        return voter
    return None

def update_voter_details(voter_id, name, email, district_id):
    conn = connect_db()
    if conn:
        cursor = conn.cursor()
        try:
            query = "UPDATE voters SET name = %s, email = %s, district_id = %s WHERE voter_id = %s"
            cursor.execute(query, (name, email, district_id, voter_id))
            conn.commit()
            st.success("Voter details updated successfully!")
            return True
        except Error as e:
            st.error(f"Failed to update details: {e}")
            return False
        finally:
            conn.close()
    return False

def get_candidates_by_district_sp(district_id):
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.callproc('sp_get_candidates_by_district', (district_id,))
            for result in cursor.stored_results():
                candidates = result.fetchall()
                conn.close()
                return candidates
        except Error as e:
            st.error(f"Error fetching candidates: {e}")
            conn.close()
            return []
    return []

def get_candidates(district_id=None):
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT c.candidate_id, c.name, c.vote_count, c.status,
                   p.name as party_name, d.name as district_name 
            FROM candidates c
            LEFT JOIN parties p ON c.party_id = p.party_id
            LEFT JOIN districts d ON c.district_id = d.district_id
        """
        params = []
        if district_id:
            query += " WHERE c.district_id = %s AND c.status = 'Active'"
            params.append(district_id)
        query += " ORDER BY c.vote_count DESC, c.name"
        cursor.execute(query, params)
        candidates = cursor.fetchall()
        conn.close()
        return candidates
    return []

def add_candidate(name, party_id, district_id):
    conn = connect_db()
    if conn:
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO candidates (name, party_id, district_id) VALUES (%s, %s, %s)", 
                           (name, party_id, district_id))
            conn.commit()
            st.success(f"Candidate {name} added successfully!")
        except Error as e:
            st.error(f"Failed to add candidate: {e}")
        finally:
            conn.close()

def add_party(name, symbol, leader):
    conn = connect_db()
    if conn:
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO parties (name, symbol_details, leader_info) VALUES (%s, %s, %s)", 
                           (name, symbol, leader))
            conn.commit()
            st.success(f"Party '{name}' registered successfully!")
        except Error as e:
            if e.errno == 1062:
                st.error(f"Party name '{name}' already exists.")
            else:
                st.error(f"Failed to register party: {e}")
        finally:
            conn.close()

def cast_vote(voter_id, candidate_id):
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT has_voted FROM voters WHERE voter_id = %s", (voter_id,))
            voter = cursor.fetchone()
            
            if voter and voter['has_voted']:
                st.warning("You have already voted.")
                conn.close()
                return False
            
            cursor.execute("INSERT INTO votes (voter_id, candidate_id) VALUES (%s, %s)", (voter_id, candidate_id))
            cursor.execute("UPDATE voters SET has_voted = TRUE WHERE voter_id = %s", (voter_id,))
            
            conn.commit()
            st.success("Your vote has been cast successfully! ✅")
            conn.close()
            return True
        except Error as e:
            st.error(f"Failed to cast vote: {e}")
            if conn:
                conn.rollback()
                conn.close()
            return False
    return False

def generate_otp_value():
    return random.randint(100000, 999999)

def verify_otp(entered_otp, expected_otp):
    return str(entered_otp) == str(expected_otp)

def get_party_statistics_sp():
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.callproc('sp_get_party_statistics')
            for result in cursor.stored_results():
                stats = result.fetchall()
                conn.close()
                return stats
        except Error as e:
            st.error(f"Error: {e}")
            conn.close()
            return []
    return []

def get_district_results_sp(district_id):
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.callproc('sp_get_district_results', (district_id,))
            for result in cursor.stored_results():
                results = result.fetchall()
                conn.close()
                return results
        except Error as e:
            st.error(f"Error: {e}")
            conn.close()
            return []
    return []

def get_turnout_stats_sp():
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.callproc('sp_get_turnout_stats')
            for result in cursor.stored_results():
                stats = result.fetchall()
                conn.close()
                return stats
        except Error as e:
            st.error(f"Error: {e}")
            conn.close()
            return []
    return []

def get_top_candidates_sp(limit=10):
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.callproc('sp_get_top_candidates', (limit,))
            for result in cursor.stored_results():
                candidates = result.fetchall()
                conn.close()
                return candidates
        except Error as e:
            st.error(f"Error: {e}")
            conn.close()
            return []
    return []

def get_age_distribution_sp():
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.callproc('sp_get_age_distribution')
            for result in cursor.stored_results():
                distribution = result.fetchall()
                conn.close()
                return distribution
        except Error as e:
            st.error(f"Error: {e}")
            conn.close()
            return []
    return []

def show_results():
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        
        st.subheader("📊 Election Results Dashboard")
        
        st.write("### 🏛️ Party-wise Results")
        party_stats = get_party_statistics_sp()
        if party_stats:
            df_parties = pd.DataFrame(party_stats)
            st.dataframe(df_parties, use_container_width=True)
        else:
            st.write("No party statistics available.")
        
        st.write("---")
        
        st.write("### 🗺️ District-wise Results & Winners")
        districts = get_districts()
        if districts:
            for district in districts:
                with st.expander(f"📍 {district['name']}"):
                    results = get_district_results_sp(district['district_id'])
                    if results:
                        df_district = pd.DataFrame(results)
                        st.dataframe(df_district, use_container_width=True)
                        
                        cursor.execute("SELECT fn_get_district_winner(%s) AS winner", (district['district_id'],))
                        winner = cursor.fetchone()
                        if winner and winner['winner'] != 'No winner yet':
                            st.success(f"🏆 Winner: {winner['winner']}")
                        
                        cursor.execute("SELECT fn_calculate_turnout(%s) AS turnout", (district['district_id'],))
                        turnout = cursor.fetchone()
                        if turnout:
                            st.info(f"📊 Voter Turnout: {turnout['turnout']}%")
                    else:
                        st.write("No results available for this district.")
        
        st.write("---")
        
        st.write("### 📈 Overall Statistics")
        col1, col2, col3 = st.columns(3)
        
        with col1:
            cursor.execute("SELECT COUNT(*) as total FROM voters")
            total_voters = cursor.fetchone()['total']
            st.metric("Total Registered Voters", total_voters)
        
        with col2:
            cursor.execute("SELECT COUNT(*) as total FROM voters WHERE has_voted = TRUE")
            voted_count = cursor.fetchone()['total']
            st.metric("Votes Cast", voted_count)
        
        with col3:
            cursor.execute("SELECT COUNT(*) as total FROM candidates WHERE status = 'Active'")
            total_candidates = cursor.fetchone()['total']
            st.metric("Active Candidates", total_candidates)
        
        conn.close()

def show_audit_log(limit=20):
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT log_id, table_name, operation_type, record_id, 
                   operation_timestamp, user_id
            FROM audit_log 
            ORDER BY operation_timestamp DESC 
            LIMIT %s
        """
        cursor.execute(query, (limit,))
        logs = cursor.fetchall()
        conn.close()
        
        if logs:
            df = pd.DataFrame(logs)
            st.dataframe(df, use_container_width=True)
        else:
            st.info("No audit logs available.")

def show_advanced_analytics():
    conn = connect_db()
    if conn:
        cursor = conn.cursor(dictionary=True)
        
        st.subheader("🔍 Advanced Analytics")
        
        st.write("### 🏅 Top 10 Candidates Overall")
        top_candidates = get_top_candidates_sp(10)
        if top_candidates:
            df1 = pd.DataFrame(top_candidates)
            st.dataframe(df1, use_container_width=True)
        
        st.write("---")
        
        st.write("### 👥 Voter Age Distribution")
        age_dist = get_age_distribution_sp()
        if age_dist:
            df2 = pd.DataFrame(age_dist)
            st.dataframe(df2, use_container_width=True)
        
        st.write("---")
        
        st.write("### 📊 Voter Turnout by District")
        turnout_stats = get_turnout_stats_sp()
        if turnout_stats:
            df3 = pd.DataFrame(turnout_stats)
            st.dataframe(df3, use_container_width=True)
        
        st.write("---")
        
        st.write("### 🗳️ District-wise Party Performance")
        query = """
            SELECT d.name AS district_name, p.name AS party_name, 
                   SUM(c.vote_count) AS total_votes
            FROM districts d
            CROSS JOIN parties p
            LEFT JOIN candidates c ON c.district_id = d.district_id AND c.party_id = p.party_id
            WHERE p.party_id IN (SELECT DISTINCT party_id FROM candidates WHERE party_id IS NOT NULL)
            GROUP BY d.district_id, p.party_id
            HAVING SUM(c.vote_count) > 0
            ORDER BY d.name, total_votes DESC
        """
        cursor.execute(query)
        party_perf = cursor.fetchall()
        if party_perf:
            df4 = pd.DataFrame(party_perf)
            st.dataframe(df4, use_container_width=True)
        
        conn.close()

# MAIN UI
st.set_page_config(page_title="E-Voting System", page_icon="🗳️", layout="wide")

st.title("🗳️ Electronic Voting System")
st.markdown("### Secure • Transparent • Reliable")

col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("System Status", "🟢 Online")
with col2:
    st.metric("Security Level", "🔒 High")
with col3:
    conn = connect_db()
    if conn:
        st.metric("Database", "🟢 Connected")
        conn.close()
    else:
        st.metric("Database", "🔴 Disconnected")

with col4:
    # Check voting time using function
    conn = connect_db()
    if conn:
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT fn_is_voting_time() AS is_time")
            result = cursor.fetchone()
            voting_status = "✅ Open" if result and result[0] else "🚫 Closed"
        except Error as e:
            st.error(f"Status check failed: {e}")
            voting_status = "⚠️ Unknown"
        finally:
            conn.close()
    else:
        voting_status = "⚠️ Unknown"
    st.metric("Voting Hours", voting_status)


menu_options = ["Voter Login", "Voter Sign Up", "Admin Panel", "View Results", "Analytics"]
menu = st.sidebar.selectbox("Menu", menu_options, key="main_menu")

if menu == "Voter Sign Up":
    st.subheader("📝 Voter Registration")
    st.info("Please provide accurate information. All fields marked with * are required.")
    
    districts_list = get_districts()
    district_options = {d['name']: d['district_id'] for d in districts_list}

    with st.form("signup_form"):
        name = st.text_input("Full Name *")
        aadhaar = st.text_input("Aadhaar Number (12 digits) *")
        voter_id = st.text_input("Create Voter ID (8-12 alphanumeric characters) *")
        password = st.text_input("Create Password *", type="password")
        confirm_password = st.text_input("Confirm Password *", type="password")
        dob = st.date_input("Date of Birth *", min_value=date(1900,1,1), max_value=date.today())
        email = st.text_input("Email (Optional)")
        selected_district_name = st.selectbox("Select Your District *", list(district_options.keys()))
        
        submitted = st.form_submit_button("Register")
        
        if submitted:
            if not (name and aadhaar and voter_id and password and confirm_password and dob and selected_district_name):
                st.warning("Please fill all required fields.")
            elif password != confirm_password:
                st.warning("Passwords do not match.")
            else:
                district_id_to_save = district_options[selected_district_name]
                if register_voter(name, aadhaar, voter_id, password, dob, email, district_id_to_save):
                    st.rerun()

elif menu == "Voter Login":
    st.subheader("🔐 Voter Authentication")

    if st.session_state.logged_in and st.session_state.otp_verified:
        st.success(f"Welcome, {st.session_state.current_voter_name}! 👋")
        
        col1, col2 = st.columns(2)
        with col1:
            st.write(f"**Voter ID:** {st.session_state.current_voter_id}")
            st.write(f"**District ID:** {st.session_state.current_voter_district_id}")
            
            conn = connect_db()
            if conn:
                cursor = conn.cursor()
                try:
                    cursor.execute("SELECT fn_get_voter_age(%s) AS age", (st.session_state.current_voter_id,))
                    age_result = cursor.fetchone()
                    if age_result:
                        st.write(f"**Age:** {age_result[0]} years")
                except:
                    pass
                finally:
                    conn.close()
        
        with col2:
            conn = connect_db()
            if conn:
                cursor = conn.cursor()
                try:
                    cursor.execute("SELECT fn_has_voter_voted(%s) AS has_voted", (st.session_state.current_voter_id,))
                    result = cursor.fetchone()
                    if result and result[0]:
                        st.warning("⚠️ You have already voted")
                    else:
                        st.success("✅ Eligible to vote")
                except:
                    pass
                finally:
                    conn.close()
        
        with st.expander("Update Profile"):
            with st.form("update_profile"):
                new_name = st.text_input("Name", value=st.session_state.current_voter_name)
                new_email = st.text_input("Email")
                districts_list = get_districts()
                district_options = {d['name']: d['district_id'] for d in districts_list}
                new_district = st.selectbox("District", list(district_options.keys()))
                
                if st.form_submit_button("Update Profile"):
                    district_id = district_options[new_district]
                    if update_voter_details(st.session_state.current_voter_id, new_name, new_email, district_id):
                        st.session_state.current_voter_name = new_name
                        st.session_state.current_voter_district_id = district_id
                        st.rerun()
        
        conn = connect_db()
        if conn:
            cursor = conn.cursor()
            cursor.execute("SELECT fn_has_voter_voted(%s) AS has_voted", (st.session_state.current_voter_id,))
            result = cursor.fetchone()
            has_voted = result[0] if result else False
            conn.close()
            
            if has_voted:
                st.info("✅ You have already cast your vote. Thank you for participating in democracy!")
            else:
                st.write("### 🗳️ Cast Your Vote")
                candidates = get_candidates_by_district_sp(st.session_state.current_voter_district_id)
                if candidates:
                    candidate_display_list = [
                        f"{c['candidate_name']} ({c['party_name']})" 
                        for c in candidates
                    ]
                    candidate_map = {
                        f"{c['candidate_name']} ({c['party_name']})": c['candidate_id'] 
                        for c in candidates
                    }

                    selected_candidate_display_name = st.radio(
                        "Choose your candidate:", candidate_display_list, key="candidate_radio_selection"
                    )
                    
                    if st.button("Cast Your Vote", type="primary", key="cast_vote_btn"):
                        if selected_candidate_display_name:
                            selected_candidate_id = candidate_map[selected_candidate_display_name]
                            if cast_vote(st.session_state.current_voter_id, selected_candidate_id):
                                st.rerun()
                else:
                    st.warning("No candidates available for your district at the moment.")

        if st.button("Logout", key="voter_logout"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()

    elif st.session_state.otp_generated and not st.session_state.otp_verified:
        st.info(f"🔐 OTP Verification Required")
        st.info(f"An OTP has been generated (for simulation): **{st.session_state.generated_otp_value}**")
        entered_otp = st.text_input("Enter OTP", key="otp_input_voter")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Verify OTP", key="verify_otp_btn"):
                if verify_otp(entered_otp, st.session_state.generated_otp_value):
                    st.session_state.otp_verified = True
                    st.session_state.logged_in = True
                    st.success("✅ OTP Verified. Proceeding to vote.")
                    st.rerun()
                else:
                    st.error("❌ Invalid OTP. Please try again.")
        with col2:
            if st.button("Cancel", key="cancel_otp_btn"):
                st.session_state.otp_generated = False
                st.session_state.generated_otp_value = None
                st.rerun()
    else: 
        with st.form("login_form"):
            st.subheader("Login to Vote")
            aadhaar = st.text_input("Aadhaar Number")
            voter_id = st.text_input("Voter ID")
            password = st.text_input("Password", type="password")
            login_button = st.form_submit_button("Login")

            if login_button:
                if not (aadhaar and voter_id and password):
                    st.warning("Please enter all credentials.")
                else:
                    voter_data = authenticate_voter(aadhaar, voter_id, password)
                    if voter_data:
                        st.session_state.current_voter_id = voter_data['voter_id']
                        st.session_state.current_voter_district_id = voter_data['district_id']
                        st.session_state.current_voter_name = voter_data['name']
                        st.session_state.generated_otp_value = generate_otp_value()
                        st.session_state.otp_generated = True
                        st.success("✅ Login successful! OTP generated.")
                        st.rerun()
                    else:
                        st.error("❌ Invalid credentials or voter not found.")

elif menu == "Admin Panel":
    st.subheader("🛠️ Administrative Panel")
    
    if not st.session_state.admin_logged_in:
        st.info("Please login with admin credentials to access administrative functions.")
        admin_user = st.text_input("Admin Username", key="admin_user_login")
        admin_pass = st.text_input("Admin Password", type="password", key="admin_pass_login")
        if st.button("Admin Login", key="admin_login_btn"):
            if authenticate_admin(admin_user, admin_pass):
                st.session_state.admin_logged_in = True
                st.rerun()
            else:
                st.error("❌ Invalid admin credentials.")
    else:
        st.success("✅ Admin login successful.")
        
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            districts = get_districts()
            st.metric("Districts", len(districts))
        with col2:
            parties = get_parties()
            st.metric("Parties", len(parties))
        with col3:
            candidates = get_candidates()
            st.metric("Candidates", len(candidates))
        with col4:
            conn = connect_db()
            if conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM voters")
                voter_count = cursor.fetchone()[0]
                st.metric("Registered Voters", voter_count)
                conn.close()
        
        admin_menu_options = ["Manage Candidates", "Manage Parties", "View Districts", 
                              "System Statistics", "Audit Log"]
        admin_action = st.sidebar.radio("Admin Actions", admin_menu_options, key="admin_action_radio")

        if admin_action == "Manage Candidates":
            st.subheader("👥 Manage Candidates")
            
            tab1, tab2, tab3 = st.tabs(["Add Candidate", "View Candidates", "Update Status"])
            
            with tab1:
                parties_list = get_parties()
                party_options = {p['name']: p['party_id'] for p in parties_list}
                districts_list = get_districts()
                district_options = {d['name']: d['district_id'] for d in districts_list}

                with st.form("add_candidate_form"):
                    name = st.text_input("Candidate Name", key="cand_name_input")
                    selected_party_name = st.selectbox("Select Party", 
                                                       ["Independent"] + list(party_options.keys()), 
                                                       key="cand_party_select")
                    selected_district_name_cand = st.selectbox("Select District", 
                                                               list(district_options.keys()), 
                                                               key="cand_dist_select")
                    add_candidate_submit = st.form_submit_button("Add Candidate")
                    if add_candidate_submit:
                        if name and selected_district_name_cand:
                            party_id_to_save = party_options.get(selected_party_name)
                            district_id_to_save_cand = district_options[selected_district_name_cand]
                            add_candidate(name, party_id_to_save, district_id_to_save_cand)
                            st.rerun()
                        else:
                            st.warning("Please enter candidate name and select district.")
            
            with tab2:
                all_candidates = get_candidates()
                if all_candidates:
                    df_candidates = pd.DataFrame(all_candidates)
                    st.dataframe(df_candidates, use_container_width=True)
                else:
                    st.info("No candidates registered yet.")
            
            with tab3:
                st.subheader("Update Candidate Status")
                all_candidates = get_candidates()
                if all_candidates:
                    candidate_selection = {
                        f"{c['candidate_id']} - {c['name']} ({c['status']})": c['candidate_id'] 
                        for c in all_candidates
                    }
                    selected_cand_display = st.selectbox("Select Candidate", list(candidate_selection.keys()))
                    new_status = st.selectbox("New Status", ["Active", "Withdrawn", "Disqualified"])
                    
                    if st.button("Update Status"):
                        cand_id = candidate_selection[selected_cand_display]
                        conn = connect_db()
                        if conn:
                            cursor = conn.cursor()
                            try:
                                cursor.callproc('sp_update_candidate_status', (cand_id, new_status))
                                conn.commit()
                                st.success(f"Updated status for candidate {cand_id} to {new_status}")
                                st.rerun()
                            except Error as e:
                                st.error(f"Failed to update status: {e}")
                            finally:
                                conn.close()
                else:
                    st.info("No candidates to update.")


        elif admin_action == "Manage Parties":
            st.subheader("🏛️ Manage Political Parties")
            
            tab1, tab2 = st.tabs(["Register Party", "View Parties"])
            
            with tab1:
                with st.form("add_party_form"):
                    p_name = st.text_input("Party Name", key="party_name_input")
                    p_symbol = st.text_input("Symbol Details", key="party_symbol_input")
                    p_leader = st.text_input("Leader Information", key="party_leader_input")
                    add_party_submit = st.form_submit_button("Register Party")
                    if add_party_submit:
                        if p_name:
                            add_party(p_name, p_symbol, p_leader)
                            st.rerun()
                        else:
                            st.warning("Party name is required.")
            
            with tab2:
                parties = get_parties()
                if parties:
                    df_parties = pd.DataFrame(parties)
                    st.dataframe(df_parties, use_container_width=True)
                else:
                    st.info("No parties registered yet.")
        
        elif admin_action == "View Districts":
            st.subheader("🗺️ Registered Districts")
            districts = get_districts()
            if districts:
                df_districts = pd.DataFrame(districts)
                st.dataframe(df_districts, use_container_width=True)
            else:
                st.info("No districts registered yet.")
        
        elif admin_action == "System Statistics":
            show_advanced_analytics()
        
        elif admin_action == "Audit Log":
            st.subheader("📋 System Audit Log")
            limit = st.slider("Number of records", 10, 100, 20)
            show_audit_log(limit)

        if st.sidebar.button("Admin Logout", key="admin_logout_btn"):
            st.session_state.admin_logged_in = False
            st.rerun()

elif menu == "View Results":
    show_results()

elif menu == "Analytics":
    st.subheader("📊 Advanced Analytics Dashboard")
    show_advanced_analytics()

st.markdown("---")
st.markdown("**Electronic Voting System** | Secure • Transparent • Reliable")
st.markdown("Developed as part of DBMS Mini-Project | Fifth Semester")