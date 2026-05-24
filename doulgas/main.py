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


class JSONStorage:
    @staticmethod
    def load(path):
        if not os.path.exists(path):
            return None
        with open(path, 'r') as f:
            return json.load(f)

    @staticmethod
    def save(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            json.dump(data, f)

class DataManager:
    def __init__(self, base_path):
        self.base = base_path

    def get_user(self, username):
        return JSONStorage.load(f"{self.base}/users/{username}.json")

    def save_user(self, username, user_data):
        JSONStorage.save(f"{self.base}/users/{username}.json", user_data)

    def create_user_account(self, username, password):
        path = f"{self.base}/users/{username}.json"
        if os.path.exists(path):
            return False
        hashed_pw = generate_password_hash(password)
        user_data = {
            "username": username, 
            "password": hashed_pw, 
            "servers": [], 
            "notifications": []
        }
        self.save_user(username, user_data)
        return True

    def get_server_info(self, server_id):
        return JSONStorage.load(f"{self.base}/servers/{server_id}/info.json")

    def save_server_info(self, server_id, info):
        JSONStorage.save(f"{self.base}/servers/{server_id}/info.json", info)

    def get_members(self, server_id):
        return JSONStorage.load(f"{self.base}/servers/{server_id}/members.json") or []

    def save_members(self, server_id, members):
        JSONStorage.save(f"{self.base}/servers/{server_id}/members.json", members)

    def is_member(self, username, server_id):
        return username in self.get_members(server_id)

    def is_admin(self, username, server_id):
        info = self.get_server_info(server_id)
        if not info: return False
        return info.get('owner') == username or username in info.get('admins', [])

    def is_owner(self, username, server_id):
        info = self.get_server_info(server_id)
        return info.get('owner') == username if info else False

    def load_channel(self, server_id, channel):
        path = f"{self.base}/servers/{server_id}/channels/{channel}.json"
        data = JSONStorage.load(path)
        if data is None:
            return None, path
        if isinstance(data, list): # Migration
            data = {"type": "text", "messages": data}
        return data, path

    def save_channel(self, path, data):
        JSONStorage.save(path, data)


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
db = DataManager(os.path.join(os.getcwd(), "data"))

# Helpers
def valid_id(value):
    return isinstance(value, str) and value.isalnum()

def now_ts():
    return int(time.time() * 1000)

@app.route('/')
def index():
    return send_from_directory('static', 'index.html')

@app.route('/user/login', methods=['POST'])
def login():
    data = request.get_json()
    username, password = data.get('username'), data.get('password')
    user = db.get_user(username)
    if user and check_password_hash(user.get('password', ''), password):
        resp = jsonify({"status": "success"})
        set_access_cookies(resp, create_access_token(identity=username))
        set_refresh_cookies(resp, create_refresh_token(identity=username))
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
    resp = jsonify({"status": "success"})
    set_access_cookies(resp, create_access_token(identity=username))
    return resp

@app.route('/user/create', methods=['POST'])
def create_user():
    data = request.get_json()
    username, password = data.get('username'), data.get('password')
    if not username or not password:
        return jsonify({"status": "error", "msg": "Missing fields"}), 400
    if db.create_user_account(username, password):
        return jsonify({"status": "success"})
    return jsonify({"status": "error", "msg": "User exists"}), 400

@app.route('/user/servers', methods=['GET'])
@jwt_required()
def get_user_servers():
    username = get_jwt_identity()
    user = db.get_user(username)
    if not user: return jsonify([])
    result = []
    for sid in user.get('servers', []):
        info = db.get_server_info(sid)
        result.append({"id": sid, "name": info.get('name', sid) if info else sid})
    return jsonify(result)

@app.route('/user/notifications', methods=['GET'])
@jwt_required()
def get_notifications():
    user = db.get_user(get_jwt_identity())
    return jsonify(user.get('notifications', []) if user else [])

@app.route('/user/notifications/dismiss', methods=['POST'])
@jwt_required()
def dismiss_notification():
    username = get_jwt_identity()
    notif_id = request.get_json().get('id')
    user = db.get_user(username)
    if not user: return jsonify({"status": "error"}), 404
    user['notifications'] = [n for n in user.get('notifications', []) if n.get('id') != notif_id]
    db.save_user(username, user)
    return jsonify({"status": "success"})


@app.route('/server/create', methods=['POST'])
@jwt_required()
def create_server():
    username = get_jwt_identity()
    data = request.get_json()
    server_id, name = data.get('server_id'), data.get('name')
    if not valid_id(server_id) or not name:
        return jsonify({"status": "error", "msg": "Invalid fields"}), 400
    
    info_path = f"{db.base}/servers/{server_id}/info.json"
    if os.path.exists(info_path):
        return jsonify({"status": "error", "msg": "Server ID already taken"}), 400
    
    db.save_server_info(server_id, {"name": name, "owner": username, "admins": []})
    db.save_members(server_id, [username])
    db.save_channel(f"{db.base}/servers/{server_id}/channels/general.json", {"type": "text", "messages": []})
    
    user = db.get_user(username)
    user['servers'].append(server_id)
    db.save_user(username, user)
    return jsonify({"status": "success"})

@app.route('/server/delete', methods=['POST'])
@jwt_required()
def delete_server():
    username = get_jwt_identity()
    server_id = request.get_json().get('server_id')
    if not valid_id(server_id): return jsonify({"status": "error"}), 400
    if not db.is_owner(username, server_id): return jsonify({"status": "error"}), 403
    
    members = db.get_members(server_id)
    shutil.rmtree(f"{db.base}/servers/{server_id}", ignore_errors=True)
    for m in members:
        user = db.get_user(m)
        if user and server_id in user.get('servers', []):
            user['servers'].remove(server_id)
            db.save_user(m, user)
    return jsonify({"status": "success"})

@app.route('/server/info/<server_id>', methods=['GET'])
@jwt_required()
def server_info(server_id):
    username = get_jwt_identity()
    if not db.is_member(username, server_id): return jsonify({"status": "error"}), 403
    info = db.get_server_info(server_id)
    if not info: return jsonify({"status": "error"}), 404
    return jsonify({
        "name": info.get("name"),
        "owner": info.get("owner"),
        "admins": info.get("admins", []),
        "members": db.get_members(server_id),
        "is_owner": info.get("owner") == username,
        "is_admin": db.is_admin(username, server_id)
    })


@app.route('/server/admin/add', methods=['POST'])
@jwt_required()
def add_admin():
    username = get_jwt_identity()
    data = request.get_json()
    sid, target = data.get('server_id'), data.get('target_user')
    if not db.is_owner(username, sid): return jsonify({"status": "error"}), 403
    if not db.is_member(target, sid): return jsonify({"status": "error", "msg": "User is not a member"}), 400
    
    info = db.get_server_info(sid)
    if target not in info.get('admins', []):
        info.setdefault('admins', []).append(target)
        db.save_server_info(sid, info)
    return jsonify({"status": "success"})

@app.route('/server/admin/remove', methods=['POST'])
@jwt_required()
def remove_admin():
    username = get_jwt_identity()
    data = request.get_json()
    sid, target = data.get('server_id'), data.get('target_user')
    if not db.is_owner(username, sid): return jsonify({"status": "error"}), 403
    
    info = db.get_server_info(sid)
    if target in info.get('admins', []):
        info['admins'].remove(target)
        db.save_server_info(sid, info)
    return jsonify({"status": "success"})


@app.route('/server/invite', methods=['POST'])
@jwt_required()
def invite_user():
    username = get_jwt_identity()
    data = request.get_json()
    sid, target_user = data.get('server_id'), data.get('target_user')
    if not valid_id(sid): return jsonify({"status": "error"}), 400
    if not db.is_admin(username, sid): return jsonify({"status": "error", "msg": "Only admins can invite"}), 403
    
    target = db.get_user(target_user)
    if not target: return jsonify({"status": "error", "msg": "User not found"}), 404
    if db.is_member(target_user, sid): return jsonify({"status": "error", "msg": "Already a member"}), 400
    
    info = db.get_server_info(sid)
    server_name = info.get('name', sid) if info else sid
    notif = {
        "id": str(now_ts()), "type": "invite", "server_id": sid, "server_name": server_name,
        "from": username, "msg": f"{username} invited you to join '{server_name}'"
    }
    target.setdefault('notifications', []).append(notif)
    db.save_user(target_user, target)
    return jsonify({"status": "success", "msg": f"Invite sent to {target_user}"})

@app.route('/server/invite/accept', methods=['POST'])
@jwt_required()
def accept_invite():
    username = get_jwt_identity()
    data = request.get_json()
    sid, notif_id = data.get('server_id'), data.get('notif_id')
    user = db.get_user(username)
    if not user: return jsonify({"status": "error"}), 404
    
    members = db.get_members(sid)
    if username not in members:
        members.append(username)
        db.save_members(sid, members)
    
    if sid not in user.get('servers', []):
        user['servers'].append(sid)
    user['notifications'] = [n for n in user.get('notifications', []) if n.get('id') != notif_id]
    db.save_user(username, user)
    return jsonify({"status": "success"})

@app.route('/server/invite/decline', methods=['POST'])
@jwt_required()
def decline_invite():
    username = get_jwt_identity()
    notif_id = request.get_json().get('notif_id')
    user = db.get_user(username)
    if not user: return jsonify({"status": "error"}), 404
    user['notifications'] = [n for n in user.get('notifications', []) if n.get('id') != notif_id]
    db.save_user(username, user)
    return jsonify({"status": "success"})


@app.route('/server/channels/<server_id>', methods=['GET'])
@jwt_required()
def get_channels(server_id):
    if not db.is_member(get_jwt_identity(), server_id): return jsonify([])
    path = f"{db.base}/servers/{server_id}/channels"
    if not os.path.exists(path): return jsonify([])
    channels = []
    for f in os.listdir(path):
        if f.endswith('.json'):
            name = f.replace('.json', '')
            data = JSONStorage.load(os.path.join(path, f))
            channels.append({"name": name, "type": data.get('type', 'text') if isinstance(data, dict) else 'text'})
    return jsonify(channels)

@app.route('/server/channel/create', methods=['POST'])
@jwt_required()
def create_channel():
    username = get_jwt_identity()
    data = request.get_json()
    sid, ch_name, ch_type = data.get('server_id'), data.get('channel_name'), data.get('channel_type', 'text')
    if not valid_id(sid) or not valid_id(ch_name): return jsonify({"status": "error"}), 400
    if not db.is_admin(username, sid): return jsonify({"status": "error"}), 403
    
    path = f"{db.base}/servers/{sid}/channels/{ch_name}.json"
    if os.path.exists(path): return jsonify({"status": "error", "msg": "Channel already exists"}), 400
    db.save_channel(path, {"type": ch_type, "messages": []})
    return jsonify({"status": "success"})

@app.route('/server/channel/delete', methods=['POST'])
@jwt_required()
def delete_channel():
    username = get_jwt_identity()
    data = request.get_json()
    sid, ch_name = data.get('server_id'), data.get('channel_name')
    if not valid_id(sid) or not valid_id(ch_name): return jsonify({"status": "error"}), 400
    if not db.is_admin(username, sid): return jsonify({"status": "error"}), 403
    path = f"{db.base}/servers/{sid}/channels/{ch_name}.json"
    if os.path.exists(path): os.remove(path)
    return jsonify({"status": "success"})

@app.route('/server/member/remove', methods=['POST'])
@jwt_required()
def remove_member():
    username = get_jwt_identity()
    data = request.get_json()
    sid, target = data.get('server_id'), data.get('target_user')
    if not db.is_admin(username, sid): return jsonify({"status": "error"}), 403
    if target == username or db.is_owner(target, sid): return jsonify({"status": "error"}), 400
    
    members = db.get_members(sid)
    if target in members:
        members.remove(target)
        db.save_members(sid, members)
        user = db.get_user(target)
        if user and sid in user.get('servers', []):
            user['servers'].remove(sid)
            db.save_user(target, user)
    return jsonify({"status": "success"})

@app.route('/message/send', methods=['POST'])
@jwt_required()
def send_message():
    username = get_jwt_identity()
    data = request.get_json()
    sid, ch, msg = data.get('server_id'), data.get('channel'), data.get('msg')
    if not db.is_member(username, sid): return jsonify({"status": "error"}), 403
    
    ch_data, path = db.load_channel(sid, ch)
    if not ch_data: return jsonify({"status": "error"}), 404
    if ch_data.get('type') != 'text': return jsonify({"status": "error", "msg": "Voice channel"}), 400
    
    entry = {"msg_id": str(now_ts()), "id": username, "message": msg, "ts": now_ts(), "edited": False}
    ch_data['messages'].append(entry)
    db.save_channel(path, ch_data)
    
    socketio.emit('new-message', {**entry, "server_id": sid, "channel": ch}, room=f"{sid}-{ch}")
    socketio.emit('unread-message', {"server_id": sid, "channel": ch, "from": username}, room=f"server-{sid}")
    return jsonify({"status": "success"})

@app.route('/message/get/<server_id>/<channel>', methods=['GET'])
@jwt_required()
def get_messages(server_id, channel):
    if not db.is_member(get_jwt_identity(), server_id): return jsonify([])
    ch_data, _ = db.load_channel(server_id, channel)
    return jsonify(ch_data.get('messages', []) if ch_data else [])

@app.route('/message/delete', methods=['POST'])
@jwt_required()
def delete_message():
    username = get_jwt_identity()
    data = request.get_json()
    sid, ch, msg_id = data.get('server_id'), data.get('channel'), data.get('msg_id')
    if not db.is_member(username, sid): return jsonify({"status": "error"}), 403
    
    ch_data, path = db.load_channel(sid, ch)
    if not ch_data: return jsonify({"status": "error"}), 404
    
    messages = ch_data.get('messages', [])
    target = next((m for m in messages if m.get('msg_id') == msg_id), None)
    if not target: return jsonify({"status": "error"}), 404
    if target['id'] != username and not db.is_admin(username, sid): return jsonify({"status": "error"}), 403
    
    ch_data['messages'] = [m for m in messages if m.get('msg_id') != msg_id]
    db.save_channel(path, ch_data)
    socketio.emit('message-deleted', {"msg_id": msg_id, "server_id": sid, "channel": ch}, room=f"{sid}-{ch}")
    return jsonify({"status": "success"})

@app.route('/message/edit', methods=['POST'])
@jwt_required()
def edit_message():
    username = get_jwt_identity()
    data = request.get_json()
    sid, ch, msg_id, new_text = data.get('server_id'), data.get('channel'), data.get('msg_id'), data.get('new_text', '').strip()
    if not new_text: return jsonify({"status": "error"}), 400
    
    ch_data, path = db.load_channel(sid, ch)
    messages = ch_data.get('messages', []) if ch_data else []
    target = next((m for m in messages if m.get('msg_id') == msg_id), None)
    if not target or target['id'] != username: return jsonify({"status": "error"}), 403
    
    target['message'], target['edited'] = new_text, True
    db.save_channel(path, ch_data)
    socketio.emit('message-edited', {"msg_id": msg_id, "new_text": new_text, "server_id": sid, "channel": ch}, room=f"{sid}-{ch}")
    return jsonify({"status": "success"})


@socketio.on('join')
def on_join(data): join_room(f"{data['server_id']}-{data['channel']}")

@socketio.on('leave')
def on_leave(data): leave_room(f"{data['server_id']}-{data['channel']}")

@socketio.on('join-server')
def on_join_server(data): join_room(f"server-{data['server_id']}")

@socketio.on('leave-server')
def on_leave_server(data): leave_room(f"server-{data['server_id']}")


@app.route('/server/join_public', methods=['POST'])
@jwt_required()
def join_public_server():
    username = get_jwt_identity()
    sid = request.get_json().get('server_id')
    info = db.get_server_info(sid)
    if not info: return jsonify({"status": "error", "msg": "Server not found"}), 404
    if info.get('visibility') != 'public': return jsonify({"status": "error", "msg": "Server is private"}), 403
    if db.is_member(username, sid): return jsonify({"status": "error"}), 400
    
    members = db.get_members(sid)
    members.append(username)
    db.save_members(sid, members)
    user = db.get_user(username)
    if sid not in user.get('servers', []):
        user['servers'].append(sid)
        db.save_user(username, user)
    return jsonify({"status": "success"})

@app.route('/message/upload_image', methods=['POST'])
@jwt_required()
def upload_image():
    username = get_jwt_identity()
    data = request.get_json()
    sid, ch, img = data.get('server_id'), data.get('channel'), data.get('image_data')
    if not db.is_member(username, sid): return jsonify({"status": "error"}), 403
    if not img or not img.startswith('data:image'): return jsonify({"status": "error"}), 400
    
    ch_data, path = db.load_channel(sid, ch)
    entry = {"msg_id": str(now_ts()), "id": username, "message": f"__IMG__{img}", "ts": now_ts(), "edited": False}
    ch_data['messages'].append(entry)
    db.save_channel(path, ch_data)
    
    socketio.emit('new-message', {**entry, "server_id": sid, "channel": ch}, room=f"{sid}-{ch}")
    socketio.emit('unread-message', {"server_id": sid, "channel": ch, "from": username}, room=f"server-{sid}")
    return jsonify({"status": "success"})

@app.route('/server/search', methods=['GET'])
@jwt_required()
def search_servers():
    query = request.args.get('q', '').lower().strip()
    if not query or not os.path.exists(f"{db.base}/servers"): return jsonify([])
    results = []
    for sid in os.listdir(f"{db.base}/servers"):
        info = db.get_server_info(sid)
        if info and info.get('visibility') == 'public':
            if query in info.get('name', '').lower() or query in sid.lower():
                results.append({"id": sid, "name": info.get('name', ''), "member_count": len(db.get_members(sid))})
    return jsonify(results[:20])

@app.route('/auth/check', methods=['GET'])
@jwt_required()
def auth_check():
    return jsonify({"status": "success", "username": get_jwt_identity()})

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000)