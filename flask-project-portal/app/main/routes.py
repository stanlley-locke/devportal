from flask import render_template, redirect, url_for
from flask_login import current_user
from app.main import bp
from app.models import Project

@bp.route('/')
@bp.route('/index')
def index():
    if current_user.is_authenticated:
        if current_user.is_developer():
            return redirect(url_for('dashboard.index'))
        else:
            # Show client dashboard with their projects
            projects = Project.query.filter_by(client_id=current_user.id).order_by(Project.created_at.desc()).all()
            return render_template('main/client_dashboard.html', projects=projects)
    
    return render_template('main/index.html', title='Dev Portal')
