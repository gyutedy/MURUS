# ARCHIVE — watchdog Cloudflare (supprimé le 2026-12-08)

Ce worker n'est **plus utilisé**. Le bot est passé en **webhook** : Telegram
appelle directement l'endpoint Modal (`murus-bot-web`) à chaque message, donc
aucun conteneur ne reste allumé et aucun watchdog n'est nécessaire.

Le worker `murus-watchdog` et son cron `*/5 * * * *` ont été **supprimés**
du compte Cloudflare (nazarik19760mtk@gmail.com). Ce dossier n'est conservé
que comme référence historique — **ne pas redéployer**.
