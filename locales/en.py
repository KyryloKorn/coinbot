"""English texts. Keys are the source-language texts used in the code."""

EN: dict[str, str] = {
    "Включены": "Enabled",
    "Выключены": "Disabled",
    (
        "⚙️ <b>Настройки</b>\n\n"
        "📊 Порог спреда: <b>{current}%</b>\n"
        "💵 Объем сделки: <b>{trade_size:.0f} USDT</b>\n"
        "{status_emoji} Уведомления: <b>{v}</b>\n\n"
        "Выберите, что вы хотите настроить:"
    ): (
        "⚙️ <b>Settings</b>\n\n"
        "📊 Spread threshold: <b>{current}%</b>\n"
        "💵 Trade size: <b>{trade_size:.0f} USDT</b>\n"
        "{status_emoji} Alerts: <b>{v}</b>\n\n"
        "Choose what you want to change:"
    ),
    (
        "📊 <b>Настройка порога спреда</b>\n\n"
        "Текущий порог спреда: <b>{current}%</b>\n\n"
        "Выберите новый порог спреда или введите вручную:"
    ): (
        "📊 <b>Spread threshold</b>\n\n"
        "Current threshold: <b>{current}%</b>\n\n"
        "Choose a new threshold or enter your own:"
    ),
    (
        "💵 <b>Настройка объема сделки (USDT)</b>\n\n"
        "Мы используем этот объем для расчета спредов по стакану (CEX) и проскальзывания пула (DEX).\n\n"
        "Текущий объем сделки: <b>{trade_size:.0f} USDT</b>\n\n"
        "Выберите новый объем сделки или введите вручную:"
    ): (
        "💵 <b>Trade size (USDT)</b>\n\n"
        "This amount is used to calculate spreads from the order book (CEX) and pool slippage (DEX).\n\n"
        "Current trade size: <b>{trade_size:.0f} USDT</b>\n\n"
        "Choose a new trade size or enter your own:"
    ),
    "✍️ Введите желаемый процент спреда (число от 0.1 до 100):": "✍️ Enter the spread percentage you want (a number from 0.1 to 100):",
    "❌ Ошибка": "❌ Error",
    (
        "✅ Порог спреда установлен: <b>{pct}%</b>\n\n"
        "Вы будете получать уведомления, когда спред >= этого значения."
    ): (
        "✅ Spread threshold set: <b>{pct}%</b>\n\n"
        "You will get alerts when the spread is at or above this value."
    ),
    "✍️ Введите желаемый объем сделки в USDT (число от 1 до 100000):": "✍️ Enter the trade size you want in USDT (a number from 1 to 100000):",
    (
        "✅ Объем сделки установлен: <b>{size:.0f} USDT</b>\n\n"
        "Спреды будут рассчитываться с учетом влияния этого объема на цену."
    ): (
        "✅ Trade size set: <b>{size:.0f} USDT</b>\n\n"
        "Spreads will now account for the price impact of this amount."
    ),
    (
        "❌ Введите число от 0.1 до 100.\n"
        "Пример: <b>3.5</b>"
    ): (
        "❌ Enter a number from 0.1 to 100.\n"
        "Example: <b>3.5</b>"
    ),
    (
        "❌ Введите число от 1 до 100000.\n"
        "Пример: <b>150</b>"
    ): (
        "❌ Enter a number from 1 to 100000.\n"
        "Example: <b>150</b>"
    ),
    "❌ Сначала нажмите /start": "❌ Send /start first",
    "включены": "enabled",
    "выключены": "disabled",
    "{emoji} Уведомления <b>{state_text}</b>": "{emoji} Alerts <b>{state_text}</b>",
    "⏳ Загрузка...": "⏳ Loading...",
    (
        "📊 <b>Текущие спреды</b>\n\n"
        "Данных пока нет. Дождитесь первого сканирования и проверки цен."
    ): (
        "📊 <b>Current spreads</b>\n\n"
        "No data yet. Wait for the first scan and price check."
    ),
    (
        "📊 <b>Текущие спреды (Страница {page}/{total_pages})</b>\n\n"
        "Всего найдено спредов: <b>{n_spreads}</b>.\n"
        "Выберите монету для просмотра деталей:"
    ): (
        "📊 <b>Current spreads (Page {page}/{total_pages})</b>\n\n"
        "Spreads found: <b>{n_spreads}</b>.\n"
        "Select a coin to see the details:"
    ),
    "❌ Неверный ID монеты": "❌ Invalid coin ID",
    "⏳ Загрузка деталей...": "⏳ Loading details...",
    (
        "❌ <b>Детали спреда недоступны</b>\n\n"
        "Возможно, данные устарели или цены больше недоступны."
    ): (
        "❌ <b>Spread details unavailable</b>\n\n"
        "The data may be outdated, or prices are no longer available."
    ),
    "🔄 Идёт сканирование...": "🔄 Scanning...",
    "✅ Ожидание": "✅ Idle",
    "Вкл": "On",
    "Выкл": "Off",
    (
        "ℹ️ <b>Статус бота</b>\n\n"
        "🪙 Отслеживаемых монет: <b>{coin_count}</b>\n"
        "📊 Ваш порог спреда: <b>{spread_pct}%</b>\n"
        "💵 Объем сделки: <b>{trade_size:.0f} USDT</b>\n"
        "{status_emoji} Уведомления: <b>{v}</b>\n"
        "🔍 Сканер: {scan_status}\n\n"
        "<b>CEX:</b> Binance, Bybit, Gate, Bitget, MEXC\n"
        "<b>DEX:</b> Ethereum, BSC, Arbitrum, Polygon, Solana, Base, Optimism, Avalanche, Tron"
    ): (
        "ℹ️ <b>Bot status</b>\n\n"
        "🪙 Tracked coins: <b>{coin_count}</b>\n"
        "📊 Your spread threshold: <b>{spread_pct}%</b>\n"
        "💵 Trade size: <b>{trade_size:.0f} USDT</b>\n"
        "{status_emoji} Alerts: <b>{v}</b>\n"
        "🔍 Scanner: {scan_status}\n\n"
        "<b>CEX:</b> Binance, Bybit, Gate, Bitget, MEXC\n"
        "<b>DEX:</b> Ethereum, BSC, Arbitrum, Polygon, Solana, Base, Optimism, Avalanche, Tron"
    ),
    "⏳ Сканирование уже выполняется": "⏳ A scan is already running",
    "🔄 Запускаю сканирование...": "🔄 Starting the scan...",
    (
        "🔄 <b>Сканирование запущено...</b>\n\n"
        "Это может занять несколько минут.\n"
        "Вы получите уведомление по завершении."
    ): (
        "🔄 <b>Scan started...</b>\n\n"
        "This may take a few minutes.\n"
        "You will be notified when it finishes."
    ),
    (
        "✅ <b>Сканирование завершено!</b>\n\n"
        "🔍 Проверено символов CEX: <b>{total_cex_symbols}</b>\n"
        "✅ Найдено совпадений: <b>{matched}</b>\n"
        "⏭ Пропущено: <b>{skipped}</b>\n"
        "❌ Ошибок: <b>{errors}</b>"
    ): (
        "✅ <b>Scan complete!</b>\n\n"
        "🔍 CEX symbols checked: <b>{total_cex_symbols}</b>\n"
        "✅ Matches found: <b>{matched}</b>\n"
        "⏭ Skipped: <b>{skipped}</b>\n"
        "❌ Errors: <b>{errors}</b>"
    ),
    (
        "❌ <b>Ошибка сканирования:</b>\n"
        "{exc}"
    ): (
        "❌ <b>Scan error:</b>\n"
        "{exc}"
    ),
    "📊 Данных о спредах пока нет. Дождитесь сканирования.": "📊 No spread data yet. Wait for a scan to finish.",
    (
        "📊 <b>Текущие спреды (Топ-10)</b>\n\n"
        "Выберите монету для просмотра деталей:"
    ): (
        "📊 <b>Current spreads (Top 10)</b>\n\n"
        "Select a coin to see the details:"
    ),
    "📊 Текущие спреды": "📊 Current spreads",
    "⚙️ Настройки": "⚙️ Settings",
    "🔔 Вкл/Выкл уведомления": "🔔 Turn alerts on/off",
    "ℹ️ Статус бота": "ℹ️ Bot status",
    "🔄 Запустить сканирование": "🔄 Start a scan",
    "📊 Изменить порог спреда": "📊 Change spread threshold",
    "💵 Изменить объем сделки": "💵 Change trade size",
    "◀️ Главное меню": "◀️ Main menu",
    "✍️ Ввести вручную": "✍️ Enter manually",
    "◀️ Назад": "◀️ Back",
    "Вперед ▶️": "Next ▶️",
    "◀️ К списку спредов": "◀️ Back to spreads",
    "🏠 Главное меню": "🏠 Main menu",
    "🔴 Откл": "🔴 Off",
    "🟡 Нет данных": "🟡 No data",
    " | Комиссия вывода: {fee} {symbol}": " | Withdrawal fee: {fee} {symbol}",
    (
        "\n"
        "    └ 🏦 CEX{net_str}: Ввод: {dep} | Вывод: {wd}{fee_str}"
    ): (
        "\n"
        "    └ 🏦 CEX{net_str}: Deposit: {dep} | Withdrawal: {wd}{fee_str}"
    ),
    " (Ср: ${effective_min_price})": " (Avg: ${effective_min_price})",
    " (Ср: ${effective_max_price})": " (Avg: ${effective_max_price})",
    "<b>{effective_spread_pct:.2f}%</b> (Сырой: {spread_pct:.2f}%)": "<b>{effective_spread_pct:.2f}%</b> (Raw: {spread_pct:.2f}%)",
    "🚨 <b>Арбитраж: {symbol}</b>": "🚨 <b>Arbitrage: {symbol}</b>",
    "💰 <b>Реальный спред: {spread_str}</b>": "💰 <b>Real spread: {spread_str}</b>",
    "💵 Объем сделки: <b>{trade_size_usd:.0f} USDT</b>": "💵 Trade size: <b>{trade_size_usd:.0f} USDT</b>",
    "📥 Будет куплено: <b>{tokens_bought:,.2f} {symbol}</b>": "📥 You buy: <b>{tokens_bought:,.2f} {symbol}</b>",
    "⛽ Комиссия сети за перевод: <b>{fee_val:,.2f} {symbol}</b>": "⛽ Network transfer fee: <b>{fee_val:,.2f} {symbol}</b>",
    "📤 Чистыми на продажу: <b>{tokens_sold:,.2f} {symbol}</b>": "📤 Net amount to sell: <b>{tokens_sold:,.2f} {symbol}</b>",
    "📈 Ожидаемая прибыль: <b>{profit_sign}{profit_usd:.2f} USDT</b>": "📈 Expected profit: <b>{profit_sign}{profit_usd:.2f} USDT</b>",
    "📥 <b>Купить ({min_label}):</b> <a href='{min_url}'>Ссылка на покупку</a>": "📥 <b>Buy ({min_label}):</b> <a href='{min_url}'>Buy link</a>",
    "📤 <b>Продать ({max_label}):</b> <a href='{max_url}'>Ссылка на продажу</a>": "📤 <b>Sell ({max_label}):</b> <a href='{max_url}'>Sell link</a>",
    "📊 Диапазон ордеров покупки ({min_label}): <b>[${first_price}]</b>": "📊 Buy order range ({min_label}): <b>[${first_price}]</b>",
    "📊 Диапазон ордеров покупки ({min_label}): <b>[${first_price} - ${last_price}]</b>": "📊 Buy order range ({min_label}): <b>[${first_price} - ${last_price}]</b>",
    "📊 Диапазон ордеров продажи ({max_label}): <b>[${first_price}]</b>": "📊 Sell order range ({max_label}): <b>[${first_price}]</b>",
    "📊 Диапазон ордеров продажи ({max_label}): <b>[${first_price} - ${last_price}]</b>": "📊 Sell order range ({max_label}): <b>[${first_price} - ${last_price}]</b>",
    "📊 <b>Все сырые цены:</b>": "📊 <b>All raw prices:</b>",
    " | Ликв: ${liquidity_usd:,.0f}": " | Liq: ${liquidity_usd:,.0f}",
    " | Объём: ${volume_24h:,.0f}": " | Volume: ${volume_24h:,.0f}",
    "🌐 English": "🌐 Русский",
    (
        "👋 <b>Добро пожаловать в CoinBot!</b>\n\n"
        "Я отслеживаю цены криптовалют на CEX и DEX биржах и уведомляю вас об арбитражных возможностях.\n\n"
        "<b>Поддерживаемые CEX:</b> Binance, Bybit, Gate, Bitget, MEXC\n"
        "<b>Поддерживаемые DEX сети:</b> Ethereum, BSC, Arbitrum, Polygon, Solana, Base, Optimism, Avalanche, Tron\n\n"
        "Выберите действие:"
    ): (
        "👋 <b>Welcome to CoinBot!</b>\n\n"
        "I track crypto prices on CEX and DEX exchanges and alert you to arbitrage opportunities.\n\n"
        "<b>Supported CEX:</b> Binance, Bybit, Gate, Bitget, MEXC\n"
        "<b>Supported DEX networks:</b> Ethereum, BSC, Arbitrum, Polygon, Solana, Base, Optimism, Avalanche, Tron\n\n"
        "Choose an action:"
    ),
}
