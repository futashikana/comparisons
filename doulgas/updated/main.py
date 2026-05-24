from flask import Flask, request, jsonify, send_from_directory
from flask_socketio import SocketIO, join_room, leave_room
from flask_cors import CORS
from flask_jwt_extended import (
    JWTManager, create_access_token, create_refresh_token,
    jwt_required, get_jwt_identity, set_access_cookies,
    set_refresh_cookies, unset_jwt_cookies
)
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import timedelta
import json, os, requests, hashlib, hmac, time, shutil

app = Flask(__name__, static_folder='static')
CORS(app, supports_credentials=True)
socketio = SocketIO(app, cors_allowed_origins="*")

app.config['JWT_SECRET_KEY'] = os.environ.get("JWT_SECRET_KEY", "dev-secret-change-this")
app.config['JWT_TOKEN_LOCATION'] = ['cookies']
app.config['JWT_COOKIE_SECURE'] = False
app.config['JWT_COOKIE_SAMESITE'] = "Strict"
app.config['JWT_COOKIE_CSRF_PROTECT'] = False
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=1)
app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=30)

jwt = JWTManager(app)
BASE = os.path.join(os.getcwd(), "data")

PNM_API_URL = "YOUR_URL"
PNM_API_KEY = "YOUR_KEY"
PNM_API_SECRET = "YOUR_SECRET"

def valid_id(value):
    return isinstance(value, str) and value.isalnum()

def load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, 'r') as f:
        return json.load(f)

def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        json.dump(data, f)

def get_user(username):
    return load_json(f"{BASE}/users/{username}.json")

def is_server_owner(username, server_id):
    info = load_json(f"{BASE}/servers/{server_id}/info.json")
    return info.get('owner') == username if info else False

def is_server_admin(username, server_id):
    info = load_json(f"{BASE}/servers/{server_id}/info.json")
    if not info:
        return False
    if info.get('owner') == username:
        return True
    return username in info.get('admins', [])

def is_server_member(username, server_id):
    members = load_json(f"{BASE}/servers/{server_id}/members.json") or []
    return username in members

def get_server_info(server_id):
    return load_json(f"{BASE}/servers/{server_id}/info.json")

def now_ts():
    return int(time.time() * 1000)

# --- Auth ---

@app.route('/')
def index():
    return send_from_directory('static', 'index.html')

@app.route('/user/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    user = get_user(username)
    if user and check_password_hash(user.get('password', ''), password):
        access_token = create_access_token(identity=username)
        refresh_token = create_refresh_token(identity=username)
        resp = jsonify({"status": "success"})
        set_access_cookies(resp, access_token)
        set_refresh_cookies(resp, refresh_token)
        return resp
    return jsonify({"status": "error"}), 401

@app.route('/user/logout', methods=['POST'])
def logout():
    resp = jsonify({"status": "success"})
    unset_jwt_cookies(resp)
    return resp

@app.route('/token/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    username = get_jwt_identity()
    access_token = create_access_token(identity=username)
    resp = jsonify({"status": "success"})
    set_access_cookies(resp, access_token)
    return resp

@app.route('/user/create', methods=['POST'])
def create_user():
    try:
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
        if not username or not password:
            return jsonify({"status": "error", "msg": "Missing fields"}), 400
        path = f"{BASE}/users/{username}.json"
        if os.path.exists(path):
            return jsonify({"status": "error", "msg": "User exists"}), 400
        hashed_pw = generate_password_hash(password)
        save_json(path, {"username": username, "password": hashed_pw, "servers": [], "notifications": []})
        return jsonify({"status": "success"})
    except Exception as e:
        print("CREATE USER ERROR:", e)
        return jsonify({"status": "error", "msg": "Server error"}), 500

@app.route('/user/servers', methods=['GET'])
@jwt_required()
def get_user_servers():
    username = get_jwt_identity()
    user = get_user(username)
    if user is None:
        return jsonify([])
    result = []
    for sid in user.get('servers', []):
        info = get_server_info(sid)
        name = info.get('name', sid) if info else sid
        result.append({"id": sid, "name": name})
    return jsonify(result)

# --- Notifications ---

@app.route('/user/notifications', methods=['GET'])
@jwt_required()
def get_notifications():
    username = get_jwt_identity()
    user = get_user(username)
    return jsonify(user.get('notifications', []) if user else [])

@app.route('/user/notifications/dismiss', methods=['POST'])
@jwt_required()
def dismiss_notification():
    username = get_jwt_identity()
    data = request.get_json()
    notif_id = data.get('id')
    user = get_user(username)
    if user is None:
        return jsonify({"status": "error"}), 404
    user['notifications'] = [n for n in user.get('notifications', []) if n.get('id') != notif_id]
    save_json(f"{BASE}/users/{username}.json", user)
    return jsonify({"status": "success"})

# --- Servers ---

@app.route('/server/create', methods=['POST'])
@jwt_required()
def create_server():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    name = data.get('name')
    if not valid_id(server_id) or not name:
        return jsonify({"status": "error", "msg": "Invalid fields"}), 400
    info_path = f"{BASE}/servers/{server_id}/info.json"
    if os.path.exists(info_path):
        return jsonify({"status": "error", "msg": "Server ID already taken"}), 400
    save_json(info_path, {"name": name, "owner": username, "admins": []})
    save_json(f"{BASE}/servers/{server_id}/members.json", [username])
    save_json(f"{BASE}/servers/{server_id}/channels/general.json", {"type": "text", "messages": []})
    user = get_user(username)
    user['servers'].append(server_id)
    save_json(f"{BASE}/users/{username}.json", user)
    return jsonify({"status": "success"})

@app.route('/server/delete', methods=['POST'])
@jwt_required()
def delete_server():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    if not valid_id(server_id):
        return jsonify({"status": "error"}), 400
    if not is_server_owner(username, server_id):
        return jsonify({"status": "error"}), 403
    # Load members BEFORE deleting the folder
    members = load_json(f"{BASE}/servers/{server_id}/members.json") or []
    shutil.rmtree(f"{BASE}/servers/{server_id}", ignore_errors=True)
    for member in members:
        user = get_user(member)
        if user and server_id in user.get('servers', []):
            user['servers'].remove(server_id)
            save_json(f"{BASE}/users/{member}.json", user)
    return jsonify({"status": "success"})

@app.route('/server/info/<server_id>', methods=['GET'])
@jwt_required()
def server_info(server_id):
    username = get_jwt_identity()
    if not is_server_member(username, server_id):
        return jsonify({"status": "error"}), 403
    info = get_server_info(server_id)
    if not info:
        return jsonify({"status": "error"}), 404
    members = load_json(f"{BASE}/servers/{server_id}/members.json") or []
    return jsonify({
        "name": info.get("name"),
        "owner": info.get("owner"),
        "admins": info.get("admins", []),
        "members": members,
        "is_owner": info.get("owner") == username,
        "is_admin": is_server_admin(username, server_id)
    })

# --- Admin management ---

@app.route('/server/admin/add', methods=['POST'])
@jwt_required()
def add_admin():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    target = data.get('target_user')
    if not is_server_owner(username, server_id):
        return jsonify({"status": "error"}), 403
    if not is_server_member(target, server_id):
        return jsonify({"status": "error", "msg": "User is not a member"}), 400
    info = get_server_info(server_id)
    admins = info.get('admins', [])
    if target not in admins:
        admins.append(target)
        info['admins'] = admins
        save_json(f"{BASE}/servers/{server_id}/info.json", info)
    return jsonify({"status": "success"})

@app.route('/server/admin/remove', methods=['POST'])
@jwt_required()
def remove_admin():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    target = data.get('target_user')
    if not is_server_owner(username, server_id):
        return jsonify({"status": "error"}), 403
    info = get_server_info(server_id)
    admins = info.get('admins', [])
    if target in admins:
        admins.remove(target)
        info['admins'] = admins
        save_json(f"{BASE}/servers/{server_id}/info.json", info)
    return jsonify({"status": "success"})

# --- Invites ---

@app.route('/server/invite', methods=['POST'])
@jwt_required()
def invite_user():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    target_user = data.get('target_user')
    if not valid_id(server_id):
        return jsonify({"status": "error"}), 400
    if not is_server_admin(username, server_id):
        return jsonify({"status": "error", "msg": "Only admins can invite"}), 403
    target = get_user(target_user)
    if target is None:
        return jsonify({"status": "error", "msg": "User not found"}), 404
    if is_server_member(target_user, server_id):
        return jsonify({"status": "error", "msg": "Already a member"}), 400
    info = get_server_info(server_id)
    server_name = info.get('name', server_id) if info else server_id
    notif_id = str(now_ts())
    notif = {
        "id": notif_id, "type": "invite",
        "server_id": server_id, "server_name": server_name,
        "from": username,
        "msg": f"{username} invited you to join '{server_name}'"
    }
    notifications = target.get('notifications', [])
    notifications.append(notif)
    target['notifications'] = notifications
    save_json(f"{BASE}/users/{target_user}.json", target)
    return jsonify({"status": "success", "msg": f"Invite sent to {target_user}"})

@app.route('/server/invite/accept', methods=['POST'])
@jwt_required()
def accept_invite():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    notif_id = data.get('notif_id')
    user = get_user(username)
    if user is None:
        return jsonify({"status": "error"}), 404
    members = load_json(f"{BASE}/servers/{server_id}/members.json") or []
    if username not in members:
        members.append(username)
        save_json(f"{BASE}/servers/{server_id}/members.json", members)
    if server_id not in user.get('servers', []):
        user['servers'].append(server_id)
    user['notifications'] = [n for n in user.get('notifications', []) if n.get('id') != notif_id]
    save_json(f"{BASE}/users/{username}.json", user)
    return jsonify({"status": "success"})

@app.route('/server/invite/decline', methods=['POST'])
@jwt_required()
def decline_invite():
    username = get_jwt_identity()
    data = request.get_json()
    notif_id = data.get('notif_id')
    user = get_user(username)
    if user is None:
        return jsonify({"status": "error"}), 404
    user['notifications'] = [n for n in user.get('notifications', []) if n.get('id') != notif_id]
    save_json(f"{BASE}/users/{username}.json", user)
    return jsonify({"status": "success"})

# --- Channels ---

@app.route('/server/channels/<server_id>', methods=['GET'])
@jwt_required()
def get_channels(server_id):
    username = get_jwt_identity()
    if not is_server_member(username, server_id):
        return jsonify([])
    path = f"{BASE}/servers/{server_id}/channels"
    if not os.path.exists(path):
        return jsonify([])
    channels = []
    for f in os.listdir(path):
        if f.endswith('.json'):
            name = f.replace('.json', '')
            data = load_json(os.path.join(path, f))
            ch_type = data.get('type', 'text') if isinstance(data, dict) else 'text'
            channels.append({"name": name, "type": ch_type})
    return jsonify(channels)

@app.route('/server/channel/create', methods=['POST'])
@jwt_required()
def create_channel():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    channel_name = data.get('channel_name')
    channel_type = data.get('channel_type', 'text')
    if not valid_id(server_id) or not valid_id(channel_name):
        return jsonify({"status": "error", "msg": "Invalid fields"}), 400
    if channel_type not in ('text', 'voice'):
        return jsonify({"status": "error", "msg": "Type must be text or voice"}), 400
    if not is_server_admin(username, server_id):
        return jsonify({"status": "error"}), 403
    path = f"{BASE}/servers/{server_id}/channels/{channel_name}.json"
    if os.path.exists(path):
        return jsonify({"status": "error", "msg": "Channel already exists"}), 400
    save_json(path, {"type": channel_type, "messages": []})
    return jsonify({"status": "success"})

@app.route('/server/channel/delete', methods=['POST'])
@jwt_required()
def delete_channel():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    channel_name = data.get('channel_name')
    if not valid_id(server_id) or not valid_id(channel_name):
        return jsonify({"status": "error"}), 400
    if not is_server_admin(username, server_id):
        return jsonify({"status": "error"}), 403
    path = f"{BASE}/servers/{server_id}/channels/{channel_name}.json"
    if os.path.exists(path):
        os.remove(path)
    return jsonify({"status": "success"})

@app.route('/server/member/remove', methods=['POST'])
@jwt_required()
def remove_member():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    target = data.get('target_user')
    if not is_server_admin(username, server_id):
        return jsonify({"status": "error"}), 403
    if target == username:
        return jsonify({"status": "error", "msg": "Cannot remove yourself"}), 400
    if is_server_owner(target, server_id):
        return jsonify({"status": "error", "msg": "Cannot remove the owner"}), 400
    members = load_json(f"{BASE}/servers/{server_id}/members.json") or []
    if target in members:
        members.remove(target)
        save_json(f"{BASE}/servers/{server_id}/members.json", members)
    user = get_user(target)
    if user and server_id in user.get('servers', []):
        user['servers'].remove(server_id)
        save_json(f"{BASE}/users/{target}.json", user)
    return jsonify({"status": "success"})

# --- Messages ---

def load_channel_data(server_id, channel):
    path = f"{BASE}/servers/{server_id}/channels/{channel}.json"
    data = load_json(path)
    if data is None:
        return None, path
    # Migrate old list format
    if isinstance(data, list):
        data = {"type": "text", "messages": data}
    return data, path

@app.route('/message/send', methods=['POST'])
@jwt_required()
def send_message():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    channel = data.get('channel')
    msg = data.get('msg')
    if not valid_id(server_id) or not valid_id(channel):
        return jsonify({"status": "error"}), 400
    if not is_server_member(username, server_id):
        return jsonify({"status": "error"}), 403
    channel_data, path = load_channel_data(server_id, channel)
    if channel_data is None:
        return jsonify({"status": "error"}), 404
    if channel_data.get('type') != 'text':
        return jsonify({"status": "error", "msg": "Voice channel"}), 400
    entry = {
        "msg_id": str(now_ts()),
        "id": username,
        "message": msg,
        "ts": now_ts(),
        "edited": False
    }
    channel_data['messages'].append(entry)
    save_json(path, channel_data)
    # Include server_id and channel in emit so frontend can filter
    emit_data = {**entry, "server_id": server_id, "channel": channel}
    socketio.emit('new-message', emit_data, room=f"{server_id}-{channel}")
    # Notify all other members in the server via a separate event
    socketio.emit('unread-message', {
        "server_id": server_id,
        "channel": channel,
        "from": username
    }, room=f"server-{server_id}")
    return jsonify({"status": "success"})

@app.route('/message/get/<server_id>/<channel>', methods=['GET'])
@jwt_required()
def get_messages(server_id, channel):
    username = get_jwt_identity()
    if not is_server_member(username, server_id):
        return jsonify([])
    channel_data, _ = load_channel_data(server_id, channel)
    if channel_data is None:
        return jsonify([])
    return jsonify(channel_data.get('messages', []))

@app.route('/message/delete', methods=['POST'])
@jwt_required()
def delete_message():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    channel = data.get('channel')
    msg_id = data.get('msg_id')
    if not valid_id(server_id) or not valid_id(channel):
        return jsonify({"status": "error"}), 400
    if not is_server_member(username, server_id):
        return jsonify({"status": "error"}), 403
    channel_data, path = load_channel_data(server_id, channel)
    if channel_data is None:
        return jsonify({"status": "error"}), 404
    messages = channel_data.get('messages', [])
    target = next((m for m in messages if m.get('msg_id') == msg_id), None)
    if target is None:
        return jsonify({"status": "error", "msg": "Message not found"}), 404
    # Allow if own message, or admin/owner
    if target['id'] != username and not is_server_admin(username, server_id):
        return jsonify({"status": "error"}), 403
    channel_data['messages'] = [m for m in messages if m.get('msg_id') != msg_id]
    save_json(path, channel_data)
    socketio.emit('message-deleted', {"msg_id": msg_id, "server_id": server_id, "channel": channel},
                  room=f"{server_id}-{channel}")
    return jsonify({"status": "success"})

@app.route('/message/edit', methods=['POST'])
@jwt_required()
def edit_message():
    username = get_jwt_identity()
    data = request.get_json()
    server_id = data.get('server_id')
    channel = data.get('channel')
    msg_id = data.get('msg_id')
    new_text = data.get('new_text', '').strip()
    if not valid_id(server_id) or not valid_id(channel) or not new_text:
        return jsonify({"status": "error"}), 400
    channel_data, path = load_channel_data(server_id, channel)
    if channel_data is None:
        return jsonify({"status": "error"}), 404
    messages = channel_data.get('messages', [])
    target = next((m for m in messages if m.get('msg_id') == msg_id), None)
    if target is None:
        return jsonify({"status": "error", "msg": "Message not found"}), 404
    if target['id'] != username:
        return jsonify({"status": "error"}), 403
    target['message'] = new_text
    target['edited'] = True
    save_json(path, channel_data)
    socketio.emit('message-edited', {"msg_id": msg_id, "new_text": new_text,
                                      "server_id": server_id, "channel": channel},
                  room=f"{server_id}-{channel}")
    return jsonify({"status": "success"})

# --- Sockets ---

@socketio.on('join')
def on_join(data):
    join_room(f"{data['server_id']}-{data['channel']}")

@socketio.on('leave')
def on_leave(data):
    leave_room(f"{data['server_id']}-{data['channel']}")

@socketio.on('join-server')
def on_join_server(data):
    # Join a server-level room to receive unread notifications
    join_room(f"server-{data['server_id']}")

@socketio.on('leave-server')
def on_leave_server(data):
    leave_room(f"server-{data['server_id']}")

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000)