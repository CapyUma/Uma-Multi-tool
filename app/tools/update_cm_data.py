"""Downloads the lists of umas, skills, Champions Meetings and racetracks again (see data_update.py). The app has a button for it when it meets
an uma or skill it doesn't know.

    python tools\\update_cm_data.py
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import data_update

if __name__ == '__main__':
    if sys.stdout: sys.stdout.reconfigure(encoding='utf-8')
    res = data_update.update()
    for n, e in res.items(): print(f'{n}: ' + (f'not updated, {e}' if e else 'updated'))
    sys.exit(any(res.values()))
