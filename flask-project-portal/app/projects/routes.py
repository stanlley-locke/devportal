from flask import render_template, redirect, url_for, flash, request, current_app, jsonify
from flask_login import login_required, current_user
from flask_socketio import emit
from werkzeug.utils import secure_filename
import os
from datetime import datetime
from app import db, socketio
from app.projects import bp
from app.models import Project, Task, ProjectFile, User
from app.projects.forms import ProjectForm, TaskForm, ProjectUpdateForm
from app.socketio_events import emit_project_update, emit_user_notification

@bp.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if current_user.is_developer():
        flash('Only clients can create projects.', 'warning')
        return redirect(url_for('main.index'))
    
    form = ProjectForm()
    if form.validate_on_submit():
        project = Project(
            title=form.title.data,
            description=form.description.data,
            category=form.category.data,
            budget=form.budget.data,
            deadline=form.deadline.data,
            client_id=current_user.id
        )
        db.session.add(project)
        db.session.commit()
        
        # Notify all developers about new project
        developers = User.query.filter_by(role='developer').all()
        for dev in developers:
            emit_user_notification(
                dev.id, 
                'new_project', 
                f'New project available: {project.title}',
                {'project_id': project.id, 'project_title': project.title}
            )
        
        flash('Project created successfully!', 'success')
        return redirect(url_for('projects.view', id=project.id))
    
    return render_template('projects/create.html', title='Create Project', form=form)

@bp.route('/view/<int:id>')
@login_required
def view(id):
    project = Project.query.get_or_404(id)
    
    # Check permissions
    if not current_user.is_developer() and project.client_id != current_user.id:
        flash('You do not have permission to view this project.', 'danger')
        return redirect(url_for('main.index'))
    
    tasks = Task.query.filter_by(project_id=project.id).order_by(Task.created_at.desc()).all()
    files = ProjectFile.query.filter_by(project_id=project.id).order_by(ProjectFile.uploaded_at.desc()).all()
    
    developer = None
    if project.developer_id:
        developer = User.query.get(project.developer_id)
    
    return render_template('projects/view.html', title=project.title, project=project, tasks=tasks, files=files, developer=developer)

@bp.route('/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit(id):
    project = Project.query.get_or_404(id)
    
    # Check permissions - only client can edit their own projects or developer assigned to project
    if not current_user.is_developer() and project.client_id != current_user.id:
        flash('You do not have permission to edit this project.', 'danger')
        return redirect(url_for('main.index'))
    
    if current_user.is_developer():
        form = ProjectUpdateForm()
        if form.validate_on_submit():
            old_status = project.status
            old_progress = project.progress_percentage
            
            project.status = form.status.data
            project.progress_percentage = form.progress_percentage.data
            project.updated_at = datetime.utcnow()
            db.session.commit()
            
            # Emit project update to project room
            emit_project_update(project.id, 'status_update', {
                'status': project.status,
                'progress': project.progress_percentage,
                'updated_by': current_user.username,
                'timestamp': project.updated_at.isoformat()
            })
            
            # Notify client of status change
            if old_status != project.status:
                emit_user_notification(
                    project.client_id,
                    'status_change',
                    f'Project "{project.title}" status changed to {project.status.replace("_", " ").title()}',
                    {'project_id': project.id, 'new_status': project.status}
                )
            
            # Notify client of significant progress updates
            if abs(old_progress - project.progress_percentage) >= 10:
                emit_user_notification(
                    project.client_id,
                    'progress_update',
                    f'Project "{project.title}" is now {project.progress_percentage}% complete',
                    {'project_id': project.id, 'progress': project.progress_percentage}
                )
            
            flash('Project updated successfully!', 'success')
            return redirect(url_for('projects.view', id=project.id))
    else:
        form = ProjectForm()
        if form.validate_on_submit():
            project.title = form.title.data
            project.description = form.description.data
            project.category = form.category.data
            project.budget = form.budget.data
            project.deadline = form.deadline.data
            project.updated_at = datetime.utcnow()
            db.session.commit()
            
            if project.developer_id:
                emit_user_notification(
                    project.developer_id,
                    'project_updated',
                    f'Project "{project.title}" details have been updated by client',
                    {'project_id': project.id}
                )
            
            flash('Project updated successfully!', 'success')
            return redirect(url_for('projects.view', id=project.id))
        
        # Pre-populate form with existing data
        form.title.data = project.title
        form.description.data = project.description
        form.category.data = project.category
        form.budget.data = project.budget
        form.deadline.data = project.deadline
    
    return render_template('projects/edit.html', title='Edit Project', form=form, project=project)

@bp.route('/accept/<int:id>')
@login_required
def accept_project(id):
    if not current_user.is_developer():
        flash('Only developers can accept projects.', 'danger')
        return redirect(url_for('main.index'))
    
    project = Project.query.get_or_404(id)
    if project.status != 'pending':
        flash('This project is no longer available.', 'warning')
        return redirect(url_for('dashboard.index'))
    
    project.developer_id = current_user.id
    project.status = 'accepted'
    project.updated_at = datetime.utcnow()
    db.session.commit()
    
    # Notify client that their project was accepted
    emit_user_notification(
        project.client_id,
        'project_accepted',
        f'Your project "{project.title}" has been accepted by {current_user.username}',
        {'project_id': project.id, 'developer': current_user.username}
    )
    
    # Emit project update
    emit_project_update(project.id, 'project_accepted', {
        'developer': current_user.username,
        'status': 'accepted',
        'timestamp': project.updated_at.isoformat()
    })
    
    flash(f'You have accepted the project: {project.title}', 'success')
    return redirect(url_for('projects.view', id=project.id))

@bp.route('/tasks/<int:project_id>/create', methods=['GET', 'POST'])
@login_required
def create_task(project_id):
    project = Project.query.get_or_404(project_id)
    
    # Only developer assigned to project can create tasks
    if not current_user.is_developer() or project.developer_id != current_user.id:
        flash('You do not have permission to create tasks for this project.', 'danger')
        return redirect(url_for('projects.view', id=project_id))
    
    form = TaskForm()
    if form.validate_on_submit():
        task = Task(
            title=form.title.data,
            description=form.description.data,
            project_id=project_id
        )
        db.session.add(task)
        db.session.commit()
        flash('Task created successfully!', 'success')
        return redirect(url_for('projects.view', id=project_id))
    
    return render_template('projects/create_task.html', title='Create Task', form=form, project=project)

@bp.route('/tasks/<int:task_id>/update', methods=['POST'])
@login_required
def update_task_status(task_id):
    task = Task.query.get_or_404(task_id)
    project = task.project
    
    # Only developer assigned to project can update tasks
    if not current_user.is_developer() or project.developer_id != current_user.id:
        return jsonify({'error': 'Permission denied'}), 403
    
    old_status = task.status
    new_status = request.json.get('status')
    
    if new_status in ['todo', 'in_progress', 'completed']:
        task.status = new_status
        if new_status == 'completed':
            task.completed_at = datetime.utcnow()
        else:
            task.completed_at = None
        
        # Update project progress based on completed tasks
        total_tasks = Task.query.filter_by(project_id=project.id).count()
        completed_tasks = Task.query.filter_by(project_id=project.id, status='completed').count()
        
        old_progress = project.progress_percentage
        if total_tasks > 0:
            project.progress_percentage = int((completed_tasks / total_tasks) * 100)
        
        project.updated_at = datetime.utcnow()
        db.session.commit()
        
        # Emit task update to project room
        emit_project_update(project.id, 'task_update', {
            'task_id': task.id,
            'task_title': task.title,
            'old_status': old_status,
            'new_status': new_status,
            'progress': project.progress_percentage,
            'updated_by': current_user.username,
            'timestamp': datetime.utcnow().isoformat()
        })
        
        # Notify client of task completion
        if new_status == 'completed' and old_status != 'completed':
            emit_user_notification(
                project.client_id,
                'task_completed',
                f'Task "{task.title}" has been completed in project "{project.title}"',
                {'project_id': project.id, 'task_id': task.id}
            )
        
        # Notify client of significant progress changes
        if abs(old_progress - project.progress_percentage) >= 5:
            emit_user_notification(
                project.client_id,
                'progress_update',
                f'Project "{project.title}" progress updated to {project.progress_percentage}%',
                {'project_id': project.id, 'progress': project.progress_percentage}
            )
        
        return jsonify({
            'success': True,
            'task_status': task.status,
            'project_progress': project.progress_percentage
        })
    
    return jsonify({'error': 'Invalid status'}), 400

@bp.route('/upload/<int:project_id>', methods=['POST'])
@login_required
def upload_file(project_id):
    project = Project.query.get_or_404(project_id)
    
    # Check permissions
    if not current_user.is_developer() and project.client_id != current_user.id:
        return jsonify({'error': 'Permission denied'}), 403
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file selected'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if file:
        filename = secure_filename(file.filename)
        # Create unique filename to avoid conflicts
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S_')
        unique_filename = timestamp + filename
        
        # Ensure upload directory exists
        upload_dir = os.path.join(current_app.root_path, 'static', 'uploads', str(project_id))
        os.makedirs(upload_dir, exist_ok=True)
        
        file_path = os.path.join(upload_dir, unique_filename)
        file.save(file_path)
        
        # Save file info to database
        project_file = ProjectFile(
            filename=unique_filename,
            original_filename=filename,
            file_path=f'uploads/{project_id}/{unique_filename}',
            file_type=filename.rsplit('.', 1)[1].lower() if '.' in filename else 'unknown',
            project_id=project_id,
            uploaded_by=current_user.id
        )
        db.session.add(project_file)
        db.session.commit()
        
        # Notify other party about file upload
        if current_user.is_developer():
            # Developer uploaded file, notify client
            emit_user_notification(
                project.client_id,
                'file_uploaded',
                f'Developer uploaded a file: {filename}',
                {'project_id': project_id, 'filename': filename}
            )
        else:
            # Client uploaded file, notify developer if assigned
            if project.developer_id:
                emit_user_notification(
                    project.developer_id,
                    'file_uploaded',
                    f'Client uploaded a file: {filename}',
                    {'project_id': project_id, 'filename': filename}
                )
        
        # Emit project update
        emit_project_update(project_id, 'file_upload', {
            'filename': filename,
            'uploaded_by': current_user.username,
            'timestamp': datetime.utcnow().isoformat()
        })
        
        return jsonify({
            'success': True,
            'filename': filename,
            'file_id': project_file.id
        })
    
    return jsonify({'error': 'File upload failed'}), 500

@bp.route('/list', endpoint='list')
@login_required
def list_projects():
    if current_user.is_developer():
        # Show all projects for developers
        projects = Project.query.order_by(Project.created_at.desc()).all()
    else:
        # Show only client's projects
        projects = Project.query.filter_by(client_id=current_user.id).order_by(Project.created_at.desc()).all()
    
    return render_template('projects/list.html', title='Projects', projects=projects)

@bp.route('/api/status')
@login_required
def api_project_status():
    """API endpoint for real-time project status updates"""
    if current_user.is_developer():
        projects = Project.query.filter_by(developer_id=current_user.id).all()
    else:
        projects = Project.query.filter_by(client_id=current_user.id).all()
    
    project_data = []
    for project in projects:
        project_data.append({
            'id': project.id,
            'title': project.title,
            'status': project.status,
            'progress_percentage': project.progress_percentage,
            'updated_at': project.updated_at.isoformat()
        })
    
    return jsonify({'projects': project_data})
