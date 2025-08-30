from flask_socketio import emit, join_room, leave_room
from flask_login import current_user
from app import socketio, db
from app.models import Project, User, Message

@socketio.on('connect')
def on_connect():
    if current_user.is_authenticated:
        # Join user to their personal room for notifications
        join_room(f'user_{current_user.id}')
        
        # Join developer to all their project rooms
        if current_user.is_developer():
            projects = Project.query.filter_by(developer_id=current_user.id).all()
            for project in projects:
                join_room(f'project_{project.id}')
        else:
            # Join client to their project rooms
            projects = Project.query.filter_by(client_id=current_user.id).all()
            for project in projects:
                join_room(f'project_{project.id}')
        
        emit('status', {'msg': f'{current_user.username} has connected'})

@socketio.on('disconnect')
def on_disconnect():
    if current_user.is_authenticated:
        # Leave all rooms
        leave_room(f'user_{current_user.id}')
        
        if current_user.is_developer():
            projects = Project.query.filter_by(developer_id=current_user.id).all()
            for project in projects:
                leave_room(f'project_{project.id}')
        else:
            projects = Project.query.filter_by(client_id=current_user.id).all()
            for project in projects:
                leave_room(f'project_{project.id}')

@socketio.on('join_project')
def on_join_project(data):
    if current_user.is_authenticated:
        project_id = data['project_id']
        project = Project.query.get(project_id)
        
        # Check if user has permission to join this project room
        if project and (project.client_id == current_user.id or 
                       (current_user.is_developer() and project.developer_id == current_user.id)):
            join_room(f'project_{project_id}')
            emit('status', {'msg': f'Joined project {project.title} room'})

@socketio.on('leave_project')
def on_leave_project(data):
    if current_user.is_authenticated:
        project_id = data['project_id']
        leave_room(f'project_{project_id}')
        emit('status', {'msg': f'Left project room'})

@socketio.on('typing')
def on_typing(data):
    """Handle typing indicators in chat"""
    if current_user.is_authenticated:
        project_id = data.get('project_id')
        is_typing = data.get('is_typing', False)
        
        project = Project.query.get(project_id)
        if project and (project.client_id == current_user.id or 
                       (current_user.is_developer() and project.developer_id == current_user.id)):
            
            # Emit typing status to other users in the project room
            emit('user_typing', {
                'user_id': current_user.id,
                'username': current_user.username,
                'is_typing': is_typing,
                'project_id': project_id
            }, room=f'project_{project_id}', include_self=False)

@socketio.on('mark_messages_read')
def on_mark_messages_read(data):
    """Handle real-time message read receipts"""
    if current_user.is_authenticated:
        project_id = data.get('project_id')
        message_ids = data.get('message_ids', [])
        
        project = Project.query.get(project_id)
        if project and (project.client_id == current_user.id or 
                       (current_user.is_developer() and project.developer_id == current_user.id)):
            
            # Mark messages as read
            messages = Message.query.filter(Message.id.in_(message_ids), Message.sender_id != current_user.id).all()
            for msg in messages:
                msg.is_read = True
            db.session.commit()
            
            # Emit read receipts to the sender
            emit('messages_read', {
                'message_ids': message_ids,
                'read_by': current_user.username,
                'project_id': project_id
            }, room=f'project_{project_id}', include_self=False)

def emit_project_update(project_id, update_type, data):
    """Helper function to emit project updates to all relevant users"""
    socketio.emit('project_update', {
        'project_id': project_id,
        'update_type': update_type,
        'data': data,
        'timestamp': data.get('timestamp', '')
    }, room=f'project_{project_id}')

def emit_user_notification(user_id, notification_type, message, data=None):
    """Helper function to emit notifications to specific users"""
    socketio.emit('user_notification', {
        'type': notification_type,
        'message': message,
        'data': data or {},
        'timestamp': ''
    }, room=f'user_{user_id}')
