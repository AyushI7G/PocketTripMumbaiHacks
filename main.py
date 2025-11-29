import streamlit as st
import google.generativeai as genai
from supabase import create_client, Client
import json
from datetime import datetime
import os
import hashlib
import string
import random
import re
import matplotlib.pyplot as plt

# Page config
st.set_page_config(
    page_title="PocketTrip",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 3rem;
        font-weight: bold;
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        text-align: center;
        padding: 1rem 0;
    }
    .room-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1.5rem;
        border-radius: 15px;
        color: white;
        margin: 1rem 0;
        box-shadow: 0 10px 30px rgba(0,0,0,0.3);
    }
    .plan-card {
        background: #f8f9fa;
        padding: 1.5rem;
        border-radius: 10px;
        border-left: 5px solid #667eea;
        margin: 1rem 0;
        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        color: #333;
    }
    .vote-badge {
        background: #ffd700;
        color: #333;
        padding: 0.3rem 0.8rem;
        border-radius: 15px;
        font-weight: bold;
        display: inline-block;
    }
    .member-badge {
        background: #e7f3ff;
        padding: 0.4rem 0.8rem;
        border-radius: 8px;
        margin: 0.2rem;
        display: inline-block;
        color: #333;
    }
    .chat-user {
        background: #e3f2fd;
        padding: 1rem;
        border-radius: 10px;
        margin: 0.5rem 0;
        color: #1565c0;
        border-left: 4px solid #1976d2;
    }
    .chat-assistant {
        background: #f3e5f5;
        padding: 1rem;
        border-radius: 10px;
        margin: 0.5rem 0;
        color: #4a148c;
        border-left: 4px solid #7b1fa2;
    }
    .split-summary {
        background: #fff3e0;
        padding: 1.5rem;
        border-radius: 10px;
        margin: 1rem 0;
        color: #e65100;
        border: 2px solid #ff9800;
    }
    .stButton>button {
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        color: white;
        border: none;
        padding: 0.75rem 2rem;
        border-radius: 25px;
        font-weight: bold;
        transition: all 0.3s;
    }
    .stButton>button:hover {
        transform: translateY(-2px);
        box-shadow: 0 5px 20px rgba(102, 126, 234, 0.4);
    }
</style>
""", unsafe_allow_html=True)


# Initialize Supabase
@st.cache_resource
def init_supabase():
    try:
        url = os.environ.get("SUPABASE_URL")
        key = os.environ.get("SUPABASE_KEY")
        if not url or not key:
            st.error("⚠️ Supabase credentials not found. Please configure environment variables.")
            st.stop()
        return create_client(url, key)
    except Exception as e:
        st.error(f"Error connecting to Supabase: {e}")
        st.stop()


# Initialize Gemini
@st.cache_resource
def init_gemini():
    try:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            st.error("⚠️ Gemini API key not found. Please configure environment variables.")
            st.stop()

        genai.configure(api_key=api_key)

        # 🔥 FIX: correct model for SDK 0.8.5
        return genai.GenerativeModel("gemini-pro")

    except Exception as e:
        st.error(f"Error initializing Gemini: {e}")
        st.stop()


supabase: Client = init_supabase()
model = init_gemini()

# ----------------- Helper Functions -----------------

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def generate_room_code():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

def authenticate_user(username, password):
    try:
        response = supabase.table('users').select('*').eq('username', username).execute()
        if response.data and len(response.data) > 0:
            user = response.data[0]
            if user['password'] == hash_password(password):
                return user
        return None
    except Exception as e:
        st.error(f"Authentication error: {e}")
        return None

def create_user(username, password, email):
    try:
        data = {
            'username': username,
            'password': hash_password(password),
            'email': email,
            'created_at': datetime.now().isoformat()
        }
        response = supabase.table('users').insert(data).execute()
        return response.data[0] if response.data else None
    except Exception as e:
        st.error(f"User creation error: {e}")
        return None

def create_room(creator_id, room_name, current_location):
    try:
        room_code = generate_room_code()
        data = {
            'room_code': room_code,
            'room_name': room_name,
            'creator_id': creator_id,
            'current_location': current_location,
            'members': json.dumps([creator_id]),
            'status': 'active',
            'created_at': datetime.now().isoformat()
        }
        response = supabase.table('rooms').insert(data).execute()
        return response.data[0] if response.data else None
    except Exception as e:
        st.error(f"Room creation error: {e}")
        return None

def join_room(room_code, user_id):
    try:
        response = supabase.table('rooms').select('*').eq('room_code', room_code).execute()
        if response.data:
            room = response.data[0]
            members = json.loads(room['members'])
            if user_id not in members:
                members.append(user_id)
                supabase.table('rooms').update({'members': json.dumps(members)}).eq('id', room['id']).execute()
            return room
        return None
    except Exception as e:
        st.error(f"Error joining room: {e}")
        return None

def get_user_rooms(user_id):
    try:
        response = supabase.table('rooms').select('*').order('created_at', desc=True).execute()
        if response.data:
            user_rooms = [room for room in response.data if user_id in json.loads(room['members'])]
            return user_rooms
        return []
    except Exception as e:
        st.error(f"Error fetching rooms: {e}")
        return []

def get_room_members(room_id):
    try:
        room = supabase.table('rooms').select('members').eq('id', room_id).execute()
        if room.data:
            member_ids = json.loads(room.data[0]['members'])
            members = []
            for mid in member_ids:
                user = supabase.table('users').select('id, username').eq('id', mid).execute()
                if user.data:
                    members.append(user.data[0])
            return members
        return []
    except Exception:
        return []


# -------------- (Stop here for part 1) --------------

# ----------------- Save Day Plan -----------------

def save_day_plan(user_id, room_id, plan_data):
    try:
        data = {
            'user_id': user_id,
            'room_id': room_id,
            'plan_data': json.dumps(plan_data),
            'votes': 0,
            'created_at': datetime.now().isoformat()
        }
        response = supabase.table('day_plans').insert(data).execute()
        return response.data[0] if response.data else None
    except Exception as e:
        st.error(f"Error saving plan: {e}")
        return None


def get_room_plans(room_id):
    try:
        response = supabase.table('day_plans').select('*').eq('room_id', room_id).order('created_at', desc=True).execute()
        if response.data:
            for plan in response.data:
                user = supabase.table('users').select('username').eq('id', plan['user_id']).execute()
                plan['username'] = user.data[0]['username'] if user.data else 'Unknown'
        return response.data
    except Exception as e:
        st.error(f"Error fetching plans: {e}")
        return []


def vote_plan(plan_id, user_id):
    try:
        vote_check = supabase.table('plan_votes').select('*').eq('plan_id', plan_id).eq('user_id', user_id).execute()
        if vote_check.data:
            st.warning("You already voted for this plan!")
            return False
        
        supabase.table('plan_votes').insert({'plan_id': plan_id, 'user_id': user_id}).execute()
        
        plan = supabase.table('day_plans').select('votes').eq('id', plan_id).execute()
        current_votes = plan.data[0]['votes'] if plan.data else 0
        supabase.table('day_plans').update({'votes': current_votes + 1}).eq('id', plan_id).execute()
        return True
    except Exception as e:
        st.error(f"Error voting: {e}")
        return False


def save_expense_message(room_id, user_id, message, response):
    try:
        data = {
            'room_id': room_id,
            'user_id': user_id,
            'message': message,
            'response': response,
            'created_at': datetime.now().isoformat()
        }
        supabase.table('split_expenses').insert(data).execute()
    except Exception as e:
        st.error(f"Error saving expense: {e}")


def get_room_expenses(room_id):
    try:
        response = supabase.table('split_expenses').select('*').eq('room_id', room_id).order('created_at', desc=False).execute()
        if response.data:
            for exp in response.data:
                user = supabase.table('users').select('username').eq('id', exp['user_id']).execute()
                exp['username'] = user.data[0]['username'] if user.data else 'Unknown'
        return response.data
    except Exception:
        return []


# ----------------- Generate Plan -----------------

def generate_day_plan(current_location, radius, budget, interests, additional_info):
    prompt = f"""
    Create a detailed ONE-DAY trip plan with these parameters:
    Current Location: {current_location}
    Search Radius: {radius} km
    Budget: ₹{budget}
    Interests: {', '.join(interests)}
    Additional Info: {additional_info}

    Provide JSON with destinations, itinerary, costs, tips.
    """

    try:
        response = model.generate_content(prompt)
        text = response.text

        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]

        return json.loads(text.strip())

    except Exception:
        return {
            "destinations": [
                {
                    "name": f"Explore {current_location}",
                    "total_cost": budget,
                    "time_slot": "all-day",
                }
            ],
            "total_budget": {
                "total": budget
            }
        }


def combine_plans(plans_data):
    prompt = f"""
    Combine all these plans into one optimized day trip:

    {json.dumps(plans_data, indent=2)}

    Return JSON only.
    """

    try:
        response = model.generate_content(prompt)
        txt = response.text
        if "```json" in txt:
            txt = txt.split("```json")[1].split("```")[0]
        return json.loads(txt.strip())
    except:
        return None


# ----------------- Expense Helpers -----------------

def process_expense_split(message, room_expenses_context):
    prompt = f"""
    You are SplitSense AI. Parse this expense message and split cost:
    {message}

    Respond conversationally with ₹ values.
    """
    try:
        response = model.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"Error processing: {e}"


def extract_split_from_message(msg):
    nums = re.findall(r'\d+', msg)
    if not nums:
        return None, None
    amount = int(nums[0])
    people = int(nums[1]) if len(nums) > 1 else 1
    return amount, people


def generate_split_chart(amount, people):
    per_person = amount / people
    fig, ax = plt.subplots(figsize=(4, 3))
    labels = [f"P{i+1}" for i in range(people)]
    values = [per_person] * people
    ax.bar(labels, values)
    ax.set_title(f"Split ₹{amount} among {people} people")
    ax.set_ylabel("Amount per person (₹)")
    return fig


# ----------------- Login Page -----------------

def login_page():
    col1, col2, col3 = st.columns([1,2,1])

    with col2:
        st.markdown('<h1 class="main-header">✈️ PocketTrip</h1>', unsafe_allow_html=True)

        tab1, tab2 = st.tabs(["Login", "Sign Up"])

        with tab1:
            with st.form("login"):
                user = st.text_input("Username")
                pw = st.text_input("Password", type="password")
                submit = st.form_submit_button("Login")

                if submit:
                    u = authenticate_user(user, pw)
                    if u:
                        st.session_state.user = u
                        st.session_state.authenticated = True
                        st.session_state.page = "rooms"
                        st.rerun()
                    else:
                        st.error("Invalid credentials")

        with tab2:
            with st.form("signup"):
                u = st.text_input("Username")
                email = st.text_input("Email")
                pw = st.text_input("Password", type="password")
                pw2 = st.text_input("Confirm Password", type="password")
                send = st.form_submit_button("Create Account")

                if send:
                    if pw == pw2:
                        new = create_user(u, pw, email)
                        if new:
                            st.success("Account created!")
                        else:
                            st.error("Account already exists")
                    else:
                        st.error("Passwords do not match")


# ----------------- Rooms Page -----------------

def rooms_page():
    st.markdown('<h1 class="main-header">🏠 Trip Rooms</h1>', unsafe_allow_html=True)

    with st.sidebar:
        st.write("Logged in as:", st.session_state.user["username"])
        if st.button("Logout"):
            st.session_state.authenticated = False
            st.session_state.page = "login"
            st.rerun()

    # Create room
    with st.form("new_room"):
        name = st.text_input("Room Name")
        loc = st.text_input("Starting Location")
        make = st.form_submit_button("Create Room")
        if make:
            r = create_room(st.session_state.user['id'], name, loc)
            if r:
                st.session_state.current_room = r
                st.session_state.page = "planning"
                st.rerun()

    # Existing rooms
    rooms = get_user_rooms(st.session_state.user['id'])
    st.write("Your Rooms:")
    for r in rooms:
        if st.button(r["room_name"]):
            st.session_state.current_room = r
            st.session_state.page = "planning"
            st.rerun()


# ----------------- Planning Page -----------------

def planning_page():
    room = st.session_state.current_room
    st.markdown(f"## Room: {room['room_name']} ({room['room_code']})")

    with st.sidebar:
        if st.button("⬅ Back"):
            st.session_state.page = "rooms"
            st.rerun()
        if st.button("💸 SplitSense"):
            st.session_state.page = "splitsense"
            st.rerun()

    tab1, tab2, tab3 = st.tabs(["Create Plan", "All Plans", "Combined Plan"])

    with tab1:
        with st.form("plan"):
            radius = st.number_input("Radius (km)", 5, 200, 20)
            budget = st.number_input("Budget (₹)", 100, 20000, 1000)
            interests = st.multiselect("Interests", ["Food","Adventure","Nature","Shopping"])
            info = st.text_area("Additional Info")
            go = st.form_submit_button("Generate")

            if go:
                p = generate_day_plan(room['current_location'], radius, budget, interests, info)
                save_day_plan(st.session_state.user['id'], room['id'], p)
                st.success("Plan saved!")
                st.rerun()

    with tab2:
        plans = get_room_plans(room['id'])
        for p in plans:
            d = json.loads(p["plan_data"])
            with st.expander(f"{p['username']}'s plan"):
                st.write(d)

    with tab3:
        plans = get_room_plans(room['id'])
        if len(plans) >= 2:
            if st.button("Combine All"):
                combined = combine_plans([json.loads(p["plan_data"]) for p in plans])
                if combined:
                    st.write(combined)


# ----------------- SplitSense Page -----------------

def splitsense_page():
    room = st.session_state.current_room
    st.markdown("## 💸 SplitSense")

    with st.sidebar:
        if st.button("⬅ Back"):
            st.session_state.page = "planning"
            st.rerun()

    expenses = get_room_expenses(room['id'])

    for e in expenses:
        st.markdown(f"**{e['username']}**: {e['message']}")
        st.markdown(f"💬 {e['response']}")

        amt, ppl = extract_split_from_message(e["message"])
        if amt:
            fig = generate_split_chart(amt, ppl)
            st.pyplot(fig)

    with st.form("add_exp"):
        msg = st.text_input("Enter expense")
        send = st.form_submit_button("Send")
        if send:
            resp = process_expense_split(msg, [])
            save_expense_message(room['id'], st.session_state.user['id'], msg, resp)
            st.rerun()


# ----------------- Main Router -----------------

def main():
    if not st.session_state.get("authenticated"):
        login_page()
    else:
        if st.session_state.page == "rooms":
            rooms_page()
        elif st.session_state.page == "planning":
            planning_page()
        elif st.session_state.page == "splitsense":
            splitsense_page()


if __name__ == "__main__":
    main()





