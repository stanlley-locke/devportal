from flask import render_template, request, jsonify
from flask_login import login_required, current_user
from flask_socketio import emit, join_room, leave_room
from datetime import datetime
from app import db, socketio
from app.chat import bp
from app.models import Project, Message, User
from app.socketio_events import emit_user_notification

@bp.route('/project/<int:project_id>')
@login_required
def project_chat(project_id):
    project = Project.query.get_or_404(project_id)
    
    # Check permissions - only client and assigned developer can access chat
    if (not current_user.is_developer() and project.client_id != current_user.id) or \
       (current_user.is_developer() and project.developer_id != current_user.id):
        flash('You do not have permission to access this chat.', 'danger')
        return redirect(url_for('main.index'))
    
    # Get chat messages for this project
    messages = Message.query.filter_by(project_id=project_id).order_by(Message.timestamp.asc()).all()
    
    # Mark messages as read for current user
    unread_messages = Message.query.filter_by(project_id=project_id, is_read=False).filter(Message.sender_id != current_user.id).all()
    for msg in unread_messages:
        msg.is_read = True
    db.session.commit()
    
    # Get other participant info
    if current_user.is_developer():
        other_user = User.query.get(project.client_id)
    else:
        other_user = User.query.get(project.developer_id) if project.developer_id else None
    
    return render_template('chat/project_chat.html', 
                         title=f'Chat - {project.title}', 
                         project=project, 
                         messages=messages,
                         other_user=other_user)

@bp.route('/api/messages/<int:project_id>')
@login_required
def get_messages(project_id):
    project = Project.query.get_or_404(project_id)
    
    # Check permissions
    if (not current_user.is_developer() and project.client_id != current_user.id) or \
       (current_user.is_developer() and project.developer_id != current_user.id):
        return jsonify({'error': 'Permission denied'}), 403
    
    messages = Message.query.filter_by(project_id=project_id).order_by(Message.timestamp.asc()).all()
    
    message_data = []
    for msg in messages:
        message_data.append({
            'id': msg.id,
            'content': msg.content,
            'sender_id': msg.sender_id,
            'sender_name': msg.sender.username,
            'timestamp': msg.timestamp.isoformat(),
            'is_read': msg.is_read
        })
    
    return jsonify({'messages': message_data})

@bp.route('/api/send', methods=['POST'])
@login_required
def send_message():
    data = request.get_json()
    project_id = data.get('project_id')
    content = data.get('content', '').strip()
    
    if not content:
        return jsonify({'error': 'Message content cannot be empty'}), 400
    
    project = Project.query.get_or_404(project_id)
    
    # Check permissions
    if (not current_user.is_developer() and project.client_id != current_user.id) or \
       (current_user.is_developer() and project.developer_id != current_user.id):
        return jsonify({'error': 'Permission denied'}), 403
    
    # Create new message
    message = Message(
        content=content,
        sender_id=current_user.id,
        project_id=project_id
    )
    db.session.add(message)
    db.session.commit()
    
    # Emit message to project chat room
    socketio.emit('new_message', {
        'id': message.id,
        'content': message.content,
        'sender_id': message.sender_id,
        'sender_name': current_user.username,
        'timestamp': message.timestamp.isoformat(),
        'project_id': project_id
    }, room=f'project_{project_id}')
    
    # Notify the other party
    if current_user.is_developer():
        # Developer sent message, notify client
        emit_user_notification(
            project.client_id,
            'new_message',
            f'New message from {current_user.username} in project "{project.title}"',
            {'project_id': project_id, 'message_preview': content[:50] + '...' if len(content) > 50 else content}
        )
    else:
        # Client sent message, notify developer if assigned
        if project.developer_id:
            emit_user_notification(
                project.developer_id,
                'new_message',
                f'New message from {current_user.username} in project "{project.title}"',
                {'project_id': project_id, 'message_preview': content[:50] + '...' if len(content) > 50 else content}
            )
    
    return jsonify({
        'success': True,
        'message': {
            'id': message.id,
            'content': message.content,
            'sender_id': message.sender_id,
            'sender_name': current_user.username,
            'timestamp': message.timestamp.isoformat()
        }
    })

@bp.route('/api/mark_read/<int:project_id>', methods=['POST'])
@login_required
def mark_messages_read(project_id):
    project = Project.query.get_or_404(project_id)
    
    # Check permissions
    if (not current_user.is_developer() and project.client_id != current_user.id) or \
       (current_user.is_developer() and project.developer_id != current_user.id):
        return jsonify({'error': 'Permission denied'}), 403
    
    # Mark all unread messages from other users as read
    unread_messages = Message.query.filter_by(project_id=project_id, is_read=False).filter(Message.sender_id != current_user.id).all()
    for msg in unread_messages:
        msg.is_read = True
    
    db.session.commit()
    
    return jsonify({'success': True, 'marked_read': len(unread_messages)})

@bp.route('/list')
@login_required
def chat_list():
    """List all project chats for the current user"""
    if current_user.is_developer():
        projects = Project.query.filter_by(developer_id=current_user.id).all()
    else:
        projects = Project.query.filter_by(client_id=current_user.id).all()
    
    chat_data = []
    for project in projects:
        # Get last message
        last_message = Message.query.filter_by(project_id=project.id).order_by(Message.timestamp.desc()).first()
        
        # Get unread count
        unread_count = Message.query.filter_by(project_id=project.id, is_read=False).filter(Message.sender_id != current_user.id).count()
        
        # Get other participant
        if current_user.is_developer():
            other_user = User.query.get(project.client_id)
        else:
            other_user = User.query.get(project.developer_id) if project.developer_id else None
        
        chat_data.append({
            'project': project,
            'last_message': last_message,
            'unread_count': unread_count,
            'other_user': other_user
        })
    
    # Sort by last message timestamp
    chat_data.sort(key=lambda x: x['last_message'].timestamp if x['last_message'] else x['project'].created_at, reverse=True)
    
    return render_template('chat/chat_list.html', title='Messages', chats=chat_data)
