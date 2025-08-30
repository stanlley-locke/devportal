from flask import render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user
from app.payments import bp
from app.models import Project, Payment, User, db
from app.payments.forms import CreateInvoiceForm, PaymentForm
import stripe
import os
from datetime import datetime, timedelta

# Set Stripe API key
stripe.api_key = os.environ.get('STRIPE_SECRET_KEY')

@bp.route('/create_invoice/<int:project_id>', methods=['GET', 'POST'])
@login_required
def create_invoice(project_id):
    project = Project.query.get_or_404(project_id)
    
    # Only developer can create invoices for their projects
    if current_user.role != 'developer' or project.developer_id != current_user.id:
        flash('Access denied.', 'error')
        return redirect(url_for('main.index'))
    
    form = CreateInvoiceForm()
    
    if form.validate_on_submit():
        try:
            # Create Stripe invoice
            stripe_customer = stripe.Customer.create(
                email=project.client.email,
                name=project.client.username
            )
            
            stripe_invoice = stripe.Invoice.create(
                customer=stripe_customer.id,
                description=f"Invoice for project: {project.title}",
                metadata={
                    'project_id': project_id,
                    'developer_id': current_user.id
                }
            )
            
            # Add invoice item
            stripe.InvoiceItem.create(
                customer=stripe_customer.id,
                invoice=stripe_invoice.id,
                amount=int(form.amount.data * 100),  # Convert to cents
                currency='usd',
                description=form.description.data
            )
            
            # Finalize invoice
            stripe_invoice = stripe.Invoice.finalize_invoice(stripe_invoice.id)
            
            # Create payment record
            payment = Payment(
                project_id=project_id,
                amount=form.amount.data,
                description=form.description.data,
                stripe_invoice_id=stripe_invoice.id,
                stripe_customer_id=stripe_customer.id,
                status='pending',
                due_date=form.due_date.data
            )
            
            db.session.add(payment)
            db.session.commit()
            
            flash('Invoice created successfully!', 'success')
            return redirect(url_for('payments.view_invoice', payment_id=payment.id))
            
        except stripe.error.StripeError as e:
            flash(f'Payment error: {str(e)}', 'error')
        except Exception as e:
            flash(f'Error creating invoice: {str(e)}', 'error')
    
    return render_template('payments/create_invoice.html', form=form, project=project)

@bp.route('/invoice/<int:payment_id>')
@login_required
def view_invoice(payment_id):
    payment = Payment.query.get_or_404(payment_id)
    project = payment.project
    
    # Check access permissions
    if current_user.id not in [project.client_id, project.developer_id]:
        flash('Access denied.', 'error')
        return redirect(url_for('main.index'))
    
    return render_template('payments/view_invoice.html', payment=payment, project=project)

@bp.route('/pay_invoice/<int:payment_id>', methods=['GET', 'POST'])
@login_required
def pay_invoice(payment_id):
    payment = Payment.query.get_or_404(payment_id)
    project = payment.project
    
    # Only client can pay invoices
    if current_user.id != project.client_id:
        flash('Access denied.', 'error')
        return redirect(url_for('main.index'))
    
    if payment.status != 'pending':
        flash('This invoice has already been processed.', 'info')
        return redirect(url_for('payments.view_invoice', payment_id=payment_id))
    
    form = PaymentForm()
    
    if form.validate_on_submit():
        try:
            # Create Stripe payment intent
            intent = stripe.PaymentIntent.create(
                amount=int(payment.amount * 100),  # Convert to cents
                currency='usd',
                metadata={
                    'payment_id': payment_id,
                    'project_id': project.id
                }
            )
            
            return render_template('payments/process_payment.html', 
                                 payment=payment, 
                                 project=project,
                                 client_secret=intent.client_secret,
                                 stripe_public_key=os.environ.get('STRIPE_PUBLIC_KEY'))
            
        except stripe.error.StripeError as e:
            flash(f'Payment error: {str(e)}', 'error')
    
    return render_template('payments/pay_invoice.html', form=form, payment=payment, project=project)

@bp.route('/payment_success/<int:payment_id>')
@login_required
def payment_success(payment_id):
    payment = Payment.query.get_or_404(payment_id)
    return render_template('payments/payment_success.html', payment=payment)

@bp.route('/payment_history')
@login_required
def payment_history():
    if current_user.role == 'client':
        payments = Payment.query.join(Project).filter(Project.client_id == current_user.id).all()
    else:  # developer
        payments = Payment.query.join(Project).filter(Project.developer_id == current_user.id).all()
    
    return render_template('payments/payment_history.html', payments=payments)

@bp.route('/webhook', methods=['POST'])
def stripe_webhook():
    payload = request.get_data(as_text=True)
    sig_header = request.headers.get('Stripe-Signature')
    endpoint_secret = os.environ.get('STRIPE_WEBHOOK_SECRET')
    
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, endpoint_secret)
    except ValueError:
        return 'Invalid payload', 400
    except stripe.error.SignatureVerificationError:
        return 'Invalid signature', 400
    
    # Handle payment success
    if event['type'] == 'payment_intent.succeeded':
        payment_intent = event['data']['object']
        payment_id = payment_intent['metadata'].get('payment_id')
        
        if payment_id:
            payment = Payment.query.get(payment_id)
            if payment:
                payment.status = 'completed'
                payment.paid_date = datetime.utcnow()
                payment.stripe_payment_intent_id = payment_intent['id']
                db.session.commit()
    
    return 'Success', 200
