import logging
import sqlite3
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler
)

# --- CONFIGURATION ---
BOT_TOKEN = "8936498171:AAFkokyE6xgpjps95yey6OKup_7SROlDj0U"
ADMIN_ID = 8719790300  # Replace with your actual Telegram User ID

# --- LOGGING ---
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# --- CONVERSATION STATES ---
ADD_PROD_NAME, ADD_PROD_PRICE, ADD_KEYS = range(3)

# --- DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect('shop.db')
    cursor = conn.cursor()
    # Products Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL
        )
    ''')
    # Keys Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS keys (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            license_key TEXT UNIQUE,
            status TEXT DEFAULT 'available',
            user_id INTEGER,
            hwid TEXT,
            FOREIGN KEY(product_id) REFERENCES products(id)
        )
    ''')
    conn.commit()
    conn.close()

# --- HELPER DECORATOR FOR ADMIN ACCESS ---
def is_admin(update: Update) -> bool:
    user = update.effective_user
    return user and user.id == ADMIN_ID

# --- COMMANDS ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Main entry point for customers and admin."""
    keyboard = [[InlineKeyboardButton("🛍️ Browse Shop", callback_data="browse_shop")]]
    
    if is_admin(update):
        keyboard.append([InlineKeyboardButton("👑 Admin Panel", callback_data="admin_panel")])
        
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("Welcome to the License Shop! Choose an option:", reply_markup=reply_markup)

# --- CUSTOMER FLOW ---
async def browse_shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    conn = sqlite3.connect('shop.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, price FROM products")
    products = cursor.fetchall()
    conn.close()
    
    if not products:
        await query.edit_message_text("No products available at the moment.", 
                                      reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="main_menu")]]))
        return

    keyboard = []
    for prod_id, name, price in products:
        keyboard.append([InlineKeyboardButton(f"{name} - ₹{price}", callback_data=f"view_prod_{prod_id}")])
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="main_menu")])
    
    await query.edit_message_text("📦 Select a product to buy:", reply_markup=InlineKeyboardMarkup(keyboard))

async def view_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    prod_id = int(query.data.split("_")[2])
    
    conn = sqlite3.connect('shop.db')
    cursor = conn.cursor()
    cursor.execute("SELECT name, price FROM products WHERE id = ?", (prod_id,))
    product = cursor.fetchone()
    
    # Check key stock
    cursor.execute("SELECT COUNT(*) FROM keys WHERE product_id = ? AND status = 'available'", (prod_id,))
    stock = cursor.fetchone()[0]
    conn.close()
    
    if not product:
        await query.edit_message_text("Product not found.")
        return

    name, price = product
    text = f"📛 **{name}**\n💵 Price: ₹{price}\n📦 Stock: {stock} keys available."
    
    keyboard = []
    if stock > 0:
        # Simplification: Directly simulates "Buy" (For Telegram Payments, use context.bot.send_invoice instead)
        keyboard.append([InlineKeyboardButton("💳 Purchase Now (Simulated)", callback_data=f"buy_{prod_id}")])
    else:
        keyboard.append([InlineKeyboardButton("❌ Out of Stock", callback_data="none")])
        
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data="browse_shop")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def handle_purchase(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Simulates immediate purchase logic. In production, trigger this after a successful payment webhook."""
    query = update.callback_query
    await query.answer()
    prod_id = int(query.data.split("_")[1])
    user_id = query.from_user.id
    
    conn = sqlite3.connect('shop.db')
    cursor = conn.cursor()
    
    # Grab one available key
    cursor.execute("SELECT id, license_key FROM keys WHERE product_id = ? AND status = 'available' LIMIT 1", (prod_id,))
    key_data = cursor.fetchone()
    
    if not key_data:
        conn.close()
        await query.edit_message_text("Sorry, it looks like this item just went out of stock!")
        return
        
    key_id, license_key = key_data
    
    # Assign key to user
    cursor.execute("UPDATE keys SET status = 'sold', user_id = ? WHERE id = ?", (user_id, key_id))
    conn.commit()
    conn.close()
    
    success_text = f"✅ **Payment Successful!**\n\n🔑 Here is your license key:\n`{license_key}`\n\n_Keep this key secure. Paste it into the launcher._"
    await query.edit_message_text(success_text, parse_mode="Markdown")

# --- ADMIN PANEL FLOW ---
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != ADMIN_ID:
        await query.answer("Access Denied.", show_alert=True)
        return
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("➕ Add Product", callback_data="admin_add_product")],
        [InlineKeyboardButton("🔑 Add License Keys", callback_data="admin_add_keys")],
        [InlineKeyboardButton("🔄 Reset a Key's HWID", callback_data="admin_reset_hwid_prompt")],
        [InlineKeyboardButton("⬅️ Exit Admin", callback_data="main_menu")]
    ]
    await query.edit_message_text("👑 **Admin Management Panel**", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# --- CONVERSATION: ADD PRODUCT ---
async def start_add_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Enter the **Name** of the new product:")
    return ADD_PROD_NAME

async def add_prod_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['new_prod_name'] = update.message.text
    await update.message.reply_text(f"Product name set to: *{update.message.text}*\nNow enter the **Price** (numbers only):", parse_mode="Markdown")
    return ADD_PROD_PRICE

async def add_prod_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        price = float(update.message.text)
    except ValueError:
        await update.message.reply_text("❌ Invalid price. Enter a number (e.g., 499 or 15.50):")
        return ADD_PROD_PRICE
        
    name = context.user_data['new_prod_name']
    
    conn = sqlite3.connect('shop.db')
    cursor = conn.cursor()
    cursor.execute("INSERT INTO products (name, price) VALUES (?, ?)", (name, price))
    conn.commit()
    conn.close()
    
    await update.message.reply_text(f"✅ Successfully added product: **{name}** at ₹{price}!", parse_mode="Markdown")
    return ConversationHandler.END

# --- CONVERSATION: BULK ADD KEYS ---
async def start_add_keys(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    conn = sqlite3.connect('shop.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, name FROM products")
    products = cursor.fetchall()
    conn.close()
    
    if not products:
        await query.edit_message_text("Create a product first before adding keys!")
        return ConversationHandler.END
        
    keyboard = [[InlineKeyboardButton(f"{name} (ID: {pid})", callback_data=f"addkeyto_{pid}")] for pid, name in products]
    await query.edit_message_text("Select which product you want to add keys to:", reply_markup=InlineKeyboardMarkup(keyboard))
    return ADD_KEYS

async def process_key_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # This captures the selection from the inline button
    query = update.callback_query
    await query.answer()
    prod_id = int(query.data.split("_")[1])
    context.user_data['target_product_id'] = prod_id
    
    await query.edit_message_text("Send me the license keys. You can send multiple keys, **one per line**:")
    return ADD_KEYS

async def save_keys(update: Update, context: ContextTypes.DEFAULT_TYPE):
    prod_id = context.user_data.get('target_product_id')
    raw_keys = update.message.text.split('\n')
    cleaned_keys = [k.strip() for k in raw_keys if k.strip()]
    
    conn = sqlite3.connect('shop.db')
    cursor = conn.cursor()
    
    added_count = 0
    for key in cleaned_keys:
        try:
            cursor.execute("INSERT INTO keys (product_id, license_key) VALUES (?, ?)", (prod_id, key))
            added_count += 1
        except sqlite3.IntegrityError:
            pass # Skip duplicate keys safely
            
    conn.commit()
    conn.close()
    
    await update.message.reply_text(f"📥 Done! Added {added_count} unique keys to the product database.")
    return ConversationHandler.END

# --- ADMIN HWID RESET ---
async def admin_reset_hwid_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("To reset a HWID, type `/resetkey <THE_LICENSE_KEY>` directly into the chat.")

async def admin_reset_hwid_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update): return
    if not context.args:
        await update.message.reply_text("❌ Usage: `/resetkey CUSTOMER-KEY-1234`")
        return
        
    target_key = context.args[0]
    conn = sqlite3.connect('shop.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM keys WHERE license_key = ?", (target_key,))
    exists = cursor.fetchone()
    
    if not exists:
        await update.message.reply_text("❌ That license key does not exist in the database.")
        conn.close()
        return
        
    cursor.execute("UPDATE keys SET hwid = NULL WHERE license_key = ?", (target_key,))
    conn.commit()
    conn.close()
    
    await update.message.reply_text(f"🔄 **HWID Reset Successful** for key:\n`{target_key}`", parse_mode="Markdown")

# --- NAVIGATION BASICS ---
async def main_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = [[InlineKeyboardButton("🛍️ Browse Shop", callback_data="browse_shop")]]
    if query.from_user.id == ADMIN_ID:
        keyboard.append([InlineKeyboardButton("👑 Admin Panel", callback_data="admin_panel")])
    await query.edit_message_text("Choose an option:", reply_markup=InlineKeyboardMarkup(keyboard))

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Action canceled.")
    return ConversationHandler.END

# --- MAIN ENGINE RUNNER ---
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    # Conversation for adding a new product
    add_product_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(start_add_product, pattern="^admin_add_product$")],
        states={
            ADD_PROD_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_prod_name)],
            ADD_PROD_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_prod_price)]
        },
        fallbacks=[CommandHandler('cancel', cancel)]
    )

    # Conversation for uploading bulk license keys
    add_keys_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(start_add_keys, pattern="^admin_add_keys$")],
        states={
            ADD_KEYS: [
                CallbackQueryHandler(process_key_upload, pattern="^addkeyto_"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, save_keys)
            ]
        },
        fallbacks=[CommandHandler('cancel', cancel)]
    )

    # Add Handlers to application context
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("resetkey", admin_reset_hwid_action))
    app.add_handler(add_product_handler)
    app.add_handler(add_keys_handler)
    app.add_handler(CallbackQueryHandler(admin_panel, pattern="^admin_panel$"))
    app.add_handler(CallbackQueryHandler(admin_reset_hwid_prompt, pattern="^admin_reset_hwid_prompt$"))
    app.add_handler(CallbackQueryHandler(browse_shop, pattern="^browse_shop$"))
    app.add_handler(CallbackQueryHandler(view_product, pattern="^view_prod_"))
    app.add_handler(CallbackQueryHandler(handle_purchase, pattern="^buy_"))
    app.add_handler(CallbackQueryHandler(main_menu_callback, pattern="^main_menu$"))

    print("🤖 Bot is live and running...")
    app.run_polling()

if __name__ == '__main__':
    main()
