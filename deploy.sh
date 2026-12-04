#!/bin/sh

# 1. Повідомлення про початок
echo -e "\033[0;32mDeploying updates to GitHub...\033[0m"

# 2. Збірка проєкту (генеруємо папку public)
# npm run build # якщо використовуєте тему як submodule, додайте --minify

# 3. Перехід у папку public (якщо ви деплоїте окрему гілку/репозиторій)
# Якщо у вас проста структура (один репо), пропустіть цей крок і робіть add з кореня

# 4. Додаємо зміни в Git
git add .

# 5. Створюємо комміт із поточною датою та часом
msg="rebuilding site $(date)"
if [ -n "$*" ]; then
	msg="$*"
fi
git commit -m "$msg"

# 6. Пушимо на сервер (зазвичай origin main або master)
git push

echo -e "\033[0;32mDone! Your site is updated.\033[0m"