from . import admin_ads, admin_channels, admin_movies, admin_people, admin_premium, admin_system, common, events, user

# Tartib muhim: avval menyu/buyruqlar, so'ng admin bo'limlari, oxirida foydalanuvchi
routers = [events.router, common.router, admin_movies.router, admin_channels.router, admin_ads.router, admin_people.router,
           admin_people.admins_router, admin_system.stats_router, admin_system.cast_router,
           admin_system.router, admin_premium.router, user.router]
