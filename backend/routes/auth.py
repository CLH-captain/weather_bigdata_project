from flask import Blueprint, jsonify, request
import mysql.connector
from config import DB_CONFIG, SECRET_KEY
import bcrypt
import jwt
import datetime
from functools import wraps

bp = Blueprint('auth', __name__, url_prefix='/api/auth')

def get_db_connection():
    conn = mysql.connector.connect(**DB_CONFIG)
    conn.set_charset_collation('utf8mb4')
    return conn

# JWT 验证装饰器
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        
        if not token:
            return jsonify({'status': 'error', 'message': '缺少认证令牌'}), 401
        
        try:
            # 移除 "Bearer " 前缀
            if token.startswith('Bearer '):
                token = token[7:]
            
            data = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
            current_user = data['user_id']
        except jwt.ExpiredSignatureError:
            return jsonify({'status': 'error', 'message': '令牌已过期'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'status': 'error', 'message': '无效的令牌'}), 401
        
        return f(current_user, *args, **kwargs)
    
    return decorated

# 1. 用户注册
@bp.route('/register', methods=['POST'])
def register():
    try:
        data = request.json
        username = data.get('username')
        password = data.get('password')
        email = data.get('email')
        
        # 验证必填字段
        if not username or not password:
            return jsonify({
                'status': 'error',
                'message': '用户名和密码不能为空'
            }), 400
        
        # 验证用户名长度
        if len(username) < 3 or len(username) > 20:
            return jsonify({
                'status': 'error',
                'message': '用户名长度必须在3-20个字符之间'
            }), 400
        
        # 验证密码长度
        if len(password) < 6:
            return jsonify({
                'status': 'error',
                'message': '密码长度至少为6个字符'
            }), 400
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # 检查用户名是否已存在
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({
                'status': 'error',
                'message': '用户名已存在'
            }), 400
        
        # 检查邮箱是否已存在
        if email:
            cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                cursor.close()
                conn.close()
                return jsonify({
                    'status': 'error',
                    'message': '邮箱已被注册'
                }), 400
        
        # 加密密码
        password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        
        # 插入新用户
        query = """
        INSERT INTO users (username, password_hash, email, created_at)
        VALUES (%s, %s, %s, %s)
        """
        cursor.execute(query, (username, password_hash, email, datetime.datetime.now()))
        conn.commit()
        
        user_id = cursor.lastrowid
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'status': 'success',
            'message': '注册成功',
            'user_id': user_id
        }), 201
        
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 2. 用户登录
@bp.route('/login', methods=['POST'])
def login():
    try:
        data = request.json
        username = data.get('username')
        password = data.get('password')
        
        if not username or not password:
            return jsonify({
                'status': 'error',
                'message': '用户名和密码不能为空'
            }), 400
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # 查询用户
        cursor.execute(
            "SELECT id, username, password_hash, email FROM users WHERE username = %s",
            (username,)
        )
        user = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if not user:
            return jsonify({
                'status': 'error',
                'message': '用户名或密码错误'
            }), 401
        
        # 验证密码
        if not bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8')):
            return jsonify({
                'status': 'error',
                'message': '用户名或密码错误'
            }), 401
        
        # 生成 JWT token（有效期24小时）
        token = jwt.encode({
            'user_id': user['id'],
            'username': user['username'],
            'exp': datetime.datetime.utcnow() + datetime.timedelta(hours=24)
        }, SECRET_KEY, algorithm='HS256')
        
        return jsonify({
            'status': 'success',
            'message': '登录成功',
            'token': token,
            'user': {
                'id': user['id'],
                'username': user['username'],
                'email': user['email']
            }
        }), 200
        
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 3. 验证 token（用于前端检查登录状态）
@bp.route('/verify', methods=['GET'])
@token_required
def verify_token(current_user):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute(
            "SELECT id, username, email FROM users WHERE id = %s",
            (current_user,)
        )
        user = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if not user:
            return jsonify({
                'status': 'error',
                'message': '用户不存在'
            }), 404
        
        return jsonify({
            'status': 'success',
            'user': user
        }), 200
        
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 4. 获取用户信息
@bp.route('/profile', methods=['GET'])
@token_required
def get_profile(current_user):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = %s",
            (current_user,)
        )
        user = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if not user:
            return jsonify({
                'status': 'error',
                'message': '用户不存在'
            }), 404
        
        return jsonify({
            'status': 'success',
            'user': user
        }), 200
        
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 5. 修改密码
@bp.route('/change-password', methods=['POST'])
@token_required
def change_password(current_user):
    try:
        data = request.json
        old_password = data.get('old_password')
        new_password = data.get('new_password')
        
        if not old_password or not new_password:
            return jsonify({
                'status': 'error',
                'message': '旧密码和新密码不能为空'
            }), 400
        
        if len(new_password) < 6:
            return jsonify({
                'status': 'error',
                'message': '新密码长度至少为6个字符'
            }), 400
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # 获取当前密码
        cursor.execute(
            "SELECT password_hash FROM users WHERE id = %s",
            (current_user,)
        )
        user = cursor.fetchone()
        
        if not user:
            cursor.close()
            conn.close()
            return jsonify({
                'status': 'error',
                'message': '用户不存在'
            }), 404
        
        # 验证旧密码
        if not bcrypt.checkpw(old_password.encode('utf-8'), user['password_hash'].encode('utf-8')):
            cursor.close()
            conn.close()
            return jsonify({
                'status': 'error',
                'message': '旧密码错误'
            }), 401
        
        # 加密新密码
        new_password_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt())
        
        # 更新密码
        cursor.execute(
            "UPDATE users SET password_hash = %s WHERE id = %s",
            (new_password_hash, current_user)
        )
        conn.commit()
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'status': 'success',
            'message': '密码修改成功'
        }), 200
        
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500
