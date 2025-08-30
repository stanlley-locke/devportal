from flask_wtf import FlaskForm
from wtforms import DecimalField, TextAreaField, DateField, SubmitField
from wtforms.validators import DataRequired, NumberRange
from datetime import datetime, timedelta

class CreateInvoiceForm(FlaskForm):
    amount = DecimalField('Amount ($)', validators=[DataRequired(), NumberRange(min=1)], places=2)
    description = TextAreaField('Description', validators=[DataRequired()], 
                               render_kw={'rows': 4, 'placeholder': 'Describe the work completed...'})
    due_date = DateField('Due Date', validators=[DataRequired()], 
                        default=lambda: datetime.now().date() + timedelta(days=30))
    submit = SubmitField('Create Invoice')

class PaymentForm(FlaskForm):
    submit = SubmitField('Proceed to Payment')
