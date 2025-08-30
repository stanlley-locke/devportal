from flask import render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy import func, desc
from datetime import datetime, timedelta
from app import db
from app.dashboard import bp
from app.models import Project, Task, Message, User
from app.socketio_events import emit_user_notification

@bp.route('/')
@login_required
def index():
    if not current_user.is_developer():
        flash('Access denied. Developer account required.', 'danger')
        return redirect(url_for('main.index'))
    
    # Get dashboard statistics
    stats = get_dashboard_stats()
    
    # Get recent projects
    recent_projects = Project.query.filter_by(developer_id=current_user.id)\
                                 .order_by(Project.updated_at.desc())\
                                 .limit(5).all()
    
    # Get available projects (pending projects)
    available_projects = Project.query.filter_by(status='pending')\
                                    .order_by(Project.created_at.desc())\
                                    .limit(10).all()
    
    # Get recent messages
    recent_messages = Message.query.join(Project)\
                                 .filter(Project.developer_id == current_user.id)\
                                 .filter(Message.sender_id != current_user.id)\
                                 .order_by(Message.timestamp.desc())\
                                 .limit(5).all()
    
    # Get tasks due soon
    upcoming_tasks = Task.query.join(Project)\
                              .filter(Project.developer_id == current_user.id)\
                              .filter(Task.status.in_(['todo', 'in_progress']))\
                              .order_by(Task.created_at.desc())\
                              .limit(10).all()
    
    return render_template('dashboard/index.html',
                         title='Developer Dashboard',
                         stats=stats,
                         recent_projects=recent_projects,
                         available_projects=available_projects,
                         recent_messages=recent_messages,
                         upcoming_tasks=upcoming_tasks)

@bp.route('/projects')
@login_required
def projects():
    if not current_user.is_developer():
        flash('Access denied. Developer account required.', 'danger')
        return redirect(url_for('main.index'))
    
    # Get filter parameters
    status_filter = request.args.get('status', 'all')
    sort_by = request.args.get('sort', 'updated_at')
    
    # Build query
    query = Project.query.filter_by(developer_id=current_user.id)
    
    if status_filter != 'all':
        query = query.filter_by(status=status_filter)
    
    # Apply sorting
    if sort_by == 'created_at':
        query = query.order_by(desc(Project.created_at))
    elif sort_by == 'deadline':
        query = query.order_by(Project.deadline.asc())
    elif sort_by == 'progress':
        query = query.order_by(desc(Project.progress_percentage))
    else:  # default to updated_at
        query = query.order_by(desc(Project.updated_at))
    
    projects = query.all()
    
    # Get project statistics
    project_stats = {
        'total': len(projects),
        'in_progress': len([p for p in projects if p.status == 'in_progress']),
        'completed': len([p for p in projects if p.status == 'completed']),
        'review': len([p for p in projects if p.status == 'review'])
    }
    
    return render_template('dashboard/projects.html',
                         title='My Projects',
                         projects=projects,
                         project_stats=project_stats,
                         status_filter=status_filter,
                         sort_by=sort_by)

@bp.route('/available')
@login_required
def available_projects():
    if not current_user.is_developer():
        flash('Access denied. Developer account required.', 'danger')
        return redirect(url_for('main.index'))
    
    # Get available projects (pending status, no developer assigned)
    projects = Project.query.filter_by(status='pending', developer_id=None)\
                          .order_by(Project.created_at.desc()).all()
    
    return render_template('dashboard/available_projects.html',
                         title='Available Projects',
                         projects=projects)

@bp.route('/clients')
@login_required
def clients():
    if not current_user.is_developer():
        flash('Access denied. Developer account required.', 'danger')
        return redirect(url_for('main.index'))
    
    # Get all clients who have projects with this developer
    client_projects = db.session.query(User, func.count(Project.id).label('project_count'))\
                               .join(Project, User.id == Project.client_id)\
                               .filter(Project.developer_id == current_user.id)\
                               .group_by(User.id)\
                               .all()
    
    client_data = []
    for client, project_count in client_projects:
        # Get latest project
        latest_project = Project.query.filter_by(client_id=client.id, developer_id=current_user.id)\
                                    .order_by(Project.updated_at.desc()).first()
        
        # Get unread messages count
        unread_count = Message.query.join(Project)\
                                  .filter(Project.developer_id == current_user.id)\
                                  .filter(Project.client_id == client.id)\
                                  .filter(Message.sender_id == client.id)\
                                  .filter(Message.is_read == False).count()
        
        client_data.append({
            'client': client,
            'project_count': project_count,
            'latest_project': latest_project,
            'unread_messages': unread_count
        })
    
    return render_template('dashboard/clients.html',
                         title='My Clients',
                         client_data=client_data)

@bp.route('/analytics')
@login_required
def analytics():
    if not current_user.is_developer():
        flash('Access denied. Developer account required.', 'danger')
        return redirect(url_for('main.index'))
    
    # Get analytics data
    analytics_data = get_analytics_data()
    
    return render_template('dashboard/analytics.html',
                         title='Analytics',
                         analytics=analytics_data)

@bp.route('/api/stats')
@login_required
def api_stats():
    if not current_user.is_developer():
        return jsonify({'error': 'Access denied'}), 403
    
    stats = get_dashboard_stats()
    return jsonify(stats)

@bp.route('/api/project-progress')
@login_required
def api_project_progress():
    if not current_user.is_developer():
        return jsonify({'error': 'Access denied'}), 403
    
    projects = Project.query.filter_by(developer_id=current_user.id).all()
    
    progress_data = []
    for project in projects:
        progress_data.append({
            'id': project.id,
            'title': project.title,
            'progress': project.progress_percentage,
            'status': project.status,
            'client': project.client.username
        })
    
    return jsonify({'projects': progress_data})

def get_dashboard_stats():
    """Calculate dashboard statistics for the current developer"""
    # Total projects
    total_projects = Project.query.filter_by(developer_id=current_user.id).count()
    
    # Active projects
    active_projects = Project.query.filter_by(developer_id=current_user.id)\
                                 .filter(Project.status.in_(['accepted', 'in_progress', 'review'])).count()
    
    # Completed projects
    completed_projects = Project.query.filter_by(developer_id=current_user.id, status='completed').count()
    
    # Total tasks
    total_tasks = Task.query.join(Project)\
                          .filter(Project.developer_id == current_user.id).count()
    
    # Completed tasks
    completed_tasks = Task.query.join(Project)\
                               .filter(Project.developer_id == current_user.id)\
                               .filter(Task.status == 'completed').count()
    
    # Unread messages
    unread_messages = Message.query.join(Project)\
                                 .filter(Project.developer_id == current_user.id)\
                                 .filter(Message.sender_id != current_user.id)\
                                 .filter(Message.is_read == False).count()
    
    # Average project completion rate
    avg_completion = 0
    if total_projects > 0:
        total_progress = sum([p.progress_percentage for p in Project.query.filter_by(developer_id=current_user.id).all()])
        avg_completion = total_progress / total_projects
    
    # Client count
    client_count = db.session.query(func.count(func.distinct(Project.client_id)))\
                            .filter(Project.developer_id == current_user.id).scalar()
    
    return {
        'total_projects': total_projects,
        'active_projects': active_projects,
        'completed_projects': completed_projects,
        'total_tasks': total_tasks,
        'completed_tasks': completed_tasks,
        'unread_messages': unread_messages,
        'avg_completion': round(avg_completion, 1),
        'client_count': client_count or 0
    }

def get_analytics_data():
    """Get analytics data for charts and reports"""
    # Projects by status
    status_data = db.session.query(Project.status, func.count(Project.id))\
                           .filter(Project.developer_id == current_user.id)\
                           .group_by(Project.status).all()
    
    # Projects by month (last 6 months)
    six_months_ago = datetime.utcnow() - timedelta(days=180)
    monthly_data = db.session.query(
        func.date_trunc('month', Project.created_at).label('month'),
        func.count(Project.id).label('count')
    ).filter(Project.developer_id == current_user.id)\
     .filter(Project.created_at >= six_months_ago)\
     .group_by(func.date_trunc('month', Project.created_at))\
     .order_by(func.date_trunc('month', Project.created_at)).all()
    
    # Task completion rate over time
    task_completion = db.session.query(
        func.date_trunc('week', Task.completed_at).label('week'),
        func.count(Task.id).label('completed')
    ).join(Project)\
     .filter(Project.developer_id == current_user.id)\
     .filter(Task.status == 'completed')\
     .filter(Task.completed_at >= six_months_ago)\
     .group_by(func.date_trunc('week', Task.completed_at))\
     .order_by(func.date_trunc('week', Task.completed_at)).all()
    
    # Project categories
    category_data = db.session.query(Project.category, func.count(Project.id))\
                             .filter(Project.developer_id == current_user.id)\
                             .group_by(Project.category).all()
    
    return {
        'status_distribution': dict(status_data),
        'monthly_projects': [(str(month), count) for month, count in monthly_data],
        'task_completion': [(str(week), completed) for week, completed in task_completion],
        'project_categories': dict(category_data)
    }
