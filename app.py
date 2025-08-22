from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from models import db, User, Product, Category, Sale, SaleItem
from datetime import datetime, timedelta  # timedelta is imported here
import random
import string

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///supermarket.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def generate_transaction_id():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=10))

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        else:
            flash('Invalid username or password', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    total_products = Product.query.count()
    low_stock_products = Product.query.filter(Product.quantity <= Product.min_stock).count()
    out_of_stock_products = Product.query.filter(Product.quantity == 0).count()
    
    # Get today's sales
    today = datetime.now().date()
    today_sales = Sale.query.filter(db.func.date(Sale.sale_date) == today).all()
    today_revenue = sum(sale.total_amount for sale in today_sales)
    
    return render_template('dashboard.html', 
                          total_products=total_products,
                          low_stock_products=low_stock_products,
                          out_of_stock_products=out_of_stock_products,
                          today_revenue=today_revenue)

@app.route('/products')
@login_required
def products():
    all_products = Product.query.all()
    categories = Category.query.all()
    return render_template('products.html', products=all_products, categories=categories)

@app.route('/add_product', methods=['GET', 'POST'])
@login_required
def add_product():
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        price = float(request.form.get('price'))
        cost = float(request.form.get('cost'))
        quantity = int(request.form.get('quantity'))
        min_stock = int(request.form.get('min_stock'))
        category_id = int(request.form.get('category'))
        barcode = request.form.get('barcode')
        
        new_product = Product(
            name=name,
            description=description,
            price=price,
            cost=cost,
            quantity=quantity,
            min_stock=min_stock,
            category_id=category_id,
            barcode=barcode
        )
        
        db.session.add(new_product)
        db.session.commit()
        flash('Product added successfully', 'success')
        return redirect(url_for('products'))
    
    categories = Category.query.all()
    return render_template('add_product.html', categories=categories)

@app.route('/edit_product/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_product(id):
    product = Product.query.get_or_404(id)
    
    if request.method == 'POST':
        product.name = request.form.get('name')
        product.description = request.form.get('description')
        product.price = float(request.form.get('price'))
        product.cost = float(request.form.get('cost'))
        product.quantity = int(request.form.get('quantity'))
        product.min_stock = int(request.form.get('min_stock'))
        product.category_id = int(request.form.get('category'))
        product.barcode = request.form.get('barcode')
        
        db.session.commit()
        flash('Product updated successfully', 'success')
        return redirect(url_for('products'))
    
    categories = Category.query.all()
    return render_template('edit_product.html', product=product, categories=categories)

@app.route('/delete_product/<int:id>')
@login_required
def delete_product(id):
    product = Product.query.get_or_404(id)
    db.session.delete(product)
    db.session.commit()
    flash('Product deleted successfully', 'success')
    return redirect(url_for('products'))

@app.route('/sales')
@login_required
def sales():
    all_sales = Sale.query.order_by(Sale.sale_date.desc()).all()
    return render_template('sales.html', sales=all_sales)

@app.route('/make_sale', methods=['GET', 'POST'])
@login_required
def make_sale():
    if request.method == 'POST':
        cart = request.json.get('cart')
        total_amount = float(request.json.get('total_amount'))
        amount_paid = float(request.json.get('amount_paid'))
        payment_method = request.json.get('payment_method')
        
        change_given = amount_paid - total_amount if amount_paid > total_amount else 0
        
        # Create new sale
        new_sale = Sale(
            transaction_id=generate_transaction_id(),
            total_amount=total_amount,
            amount_paid=amount_paid,
            change_given=change_given,
            payment_method=payment_method
        )
        
        db.session.add(new_sale)
        
        # Add sale items and update product quantities
        for item in cart:
            product = Product.query.get(item['id'])
            if product.quantity < item['quantity']:
                return jsonify({'success': False, 'message': f'Not enough stock for {product.name}'})
            
            sale_item = SaleItem(
                sale_id=new_sale.id,
                product_id=product.id,
                quantity=item['quantity'],
                price=item['price']
            )
            
            product.quantity -= item['quantity']
            db.session.add(sale_item)
        
        db.session.commit()
        return jsonify({'success': True, 'transaction_id': new_sale.transaction_id})
    
    products = Product.query.filter(Product.quantity > 0).all()
    return render_template('make_sale.html', products=products)

@app.route('/reports')
@login_required
def reports():
    # Get dashboard stats
    total_products = Product.query.count()
    low_stock_products = Product.query.filter(Product.quantity <= Product.min_stock).count()
    out_of_stock_products = Product.query.filter(Product.quantity == 0).count()
    
    # Get today's sales
    today = datetime.now().date()
    today_sales = Sale.query.filter(db.func.date(Sale.sale_date) == today).all()
    today_revenue = sum(sale.total_amount for sale in today_sales)
    
    # Get sales data for the last 7 days
    # REMOVE THIS LINE COMPLETELY: from datetime import timedelta
    end_date = datetime.now()
    start_date = end_date - timedelta(days=7)
    
    sales_data = Sale.query.filter(Sale.sale_date.between(start_date, end_date)).all()
    
    # Prepare data for charts
    dates = []
    revenues = []
    
    current_date = start_date
    while current_date <= end_date:
        daily_sales = Sale.query.filter(db.func.date(Sale.sale_date) == current_date.date()).all()
        daily_revenue = sum(sale.total_amount for sale in daily_sales)
        
        dates.append(current_date.strftime('%Y-%m-%d'))
        revenues.append(daily_revenue)
        
        current_date += timedelta(days=1)
    
    # Get top selling products
    top_products = db.session.query(
        Product.name, 
        db.func.sum(SaleItem.quantity).label('total_sold')
    ).join(SaleItem).group_by(Product.id).order_by(db.desc('total_sold')).limit(5).all()
    
    return render_template('reports.html', 
                          dates=dates, 
                          revenues=revenues,
                          top_products=top_products,
                          total_products=total_products,
                          low_stock_products=low_stock_products,
                          out_of_stock_products=out_of_stock_products,
                          today_revenue=today_revenue)

@app.route('/api/products')
@login_required
def api_products():
    products = Product.query.filter(Product.quantity > 0).all()
    result = []
    for product in products:
        result.append({
            'id': product.id,
            'name': product.name,
            'price': product.price,
            'quantity': product.quantity
        })
    return jsonify(result)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        # Create default admin user if not exists
        if not User.query.filter_by(username='admin').first():
            admin = User(username='admin', email='admin@supermarket.com', role='admin')
            admin.set_password('admin123')
            db.session.add(admin)
            
            # Create default categories
            categories = [
                Category(name='Fruits & Vegetables', description='Fresh fruits and vegetables'),
                Category(name='Dairy & Eggs', description='Milk, cheese, eggs and other dairy products'),
                Category(name='Meat & Seafood', description='Fresh meat and seafood'),
                Category(name='Bakery', description='Bread, cakes and pastries'),
                Category(name='Frozen Food', description='Frozen vegetables, meals and ice cream'),
                Category(name='Beverages', description='Soft drinks, juices, water and alcohol'),
                Category(name='Snacks', description='Chips, cookies, candy and other snacks'),
                Category(name='Household', description='Cleaning supplies and household items'),
                Category(name='Personal Care', description='Shampoo, soap, toothpaste and other personal care items')
            ]
            
            for category in categories:
                db.session.add(category)
            
            db.session.commit()
    
    app.run(debug=True)