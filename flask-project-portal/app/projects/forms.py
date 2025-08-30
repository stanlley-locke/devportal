from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, TextAreaField, SelectField, FloatField, DateTimeField, IntegerField, SubmitField
from wtforms.validators import DataRequired, Length, Optional, NumberRange
from datetime import datetime, timedelta

class ProjectForm(FlaskForm):
    title = StringField('Project Title', validators=[DataRequired(), Length(min=5, max=200)])
    description = TextAreaField('Project Description', validators=[DataRequired(), Length(min=20, max=2000)])
    category = SelectField('Project Category', choices=[
        ('website', 'Website'),
        ('web_app', 'Web Application'),
        ('mobile_app', 'Mobile App'),
        ('desktop_app', 'Desktop Application'),
        ('api', 'API Development'),
        ('database', 'Database Design'),
        ('other', 'Other')
    ], validators=[DataRequired()])
    budget = FloatField('Budget (USD)', validators=[Optional(), NumberRange(min=0)])
    deadline = DateTimeField('Deadline', validators=[Optional()], format='%Y-%m-%d')
    submit = SubmitField('Create Project')

class ProjectUpdateForm(FlaskForm):
    status = SelectField('Project Status', choices=[
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('in_progress', 'In Progress'),
        ('review', 'Under Review'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ], validators=[DataRequired()])
    progress_percentage = IntegerField('Progress (%)', validators=[DataRequired(), NumberRange(min=0, max=100)])
    submit = SubmitField('Update Project')

class TaskForm(FlaskForm):
    title = StringField('Task Title', validators=[DataRequired(), Length(min=3, max=200)])
    description = TextAreaField('Task Description', validators=[Optional(), Length(max=1000)])
    submit = SubmitField('Create Task')

class FileUploadForm(FlaskForm):
    file = FileField('Upload File', validators=[
        DataRequired(),
        FileAllowed(['txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif', 'doc', 'docx', 'zip'], 'Invalid file type!')
    ])
    submit = SubmitField('Upload')
