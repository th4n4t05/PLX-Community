'use strict';
const english = document.documentElement.lang === 'en';
const localized = (fr, en) => english ? en : fr;
for (const panel of document.querySelectorAll('[data-password-rules]')) {
    const form = panel.closest('form');
    const field = form.querySelector('input[name="new_password1"], input[name="password1"]');
    if (!field) continue;
    // Move criteria just after the new-password field, before confirmation.
    const fieldRow = field.closest('p');
    if (fieldRow) fieldRow.after(panel);
    const summary = panel.querySelector('[data-password-summary]');
    const update = () => {
        const value = field.value;
        const rules = {
            length: Array.from(value).length >= 8,
            upper: /\p{Lu}/u.test(value), lower: /\p{Ll}/u.test(value),
            digit: /\p{Nd}/u.test(value), special: /[\p{P}\p{S}]/u.test(value)
        };
        for (const item of panel.querySelectorAll('[data-rule]')) {
            const ok = rules[item.dataset.rule];
            item.classList.toggle('rule-ok', ok);
            item.dataset.status = ok ? 'ok' : 'pending';
            let marker = item.querySelector('.rule-marker');
            if (!marker) {
                marker = document.createElement('span');
                marker.className = 'rule-marker';
                item.prepend(marker);
            }
            marker.textContent = ok ? '✓ ' : '○ ';
            marker.setAttribute('aria-label', ok ? localized('Respecté : ', 'Met: ') : localized('Non respecté : ', 'Not met: '));
        }
        const count = Object.values(rules).filter(Boolean).length;
        const message = count === 5 ? localized('5/5 critères respectés. Le serveur vérifiera aussi les mots de passe courants et la proximité avec ton identifiant.', '5/5 requirements met. The server will also check common passwords and similarity to your username.') : localized(`${count}/5 critères respectés. Choisis un mot de passe unique, difficile à deviner.`, `${count}/5 requirements met. Choose a unique, hard-to-guess password.`);
        if (summary.textContent !== message) summary.textContent = message;
    };
    for (const input of form.querySelectorAll('input[type="password"]')) {
        const toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'password-toggle';
        toggle.textContent = localized('Afficher', 'Show');
        toggle.setAttribute('aria-pressed', 'false');
        const label = input.labels && input.labels[0];
        toggle.setAttribute('aria-label', localized('Afficher ou masquer : ', 'Show or hide: ') + (label ? label.textContent : localized('mot de passe', 'password')));
        toggle.addEventListener('click', () => {
            const show = input.type === 'password';
            input.type = show ? 'text' : 'password';
            toggle.textContent = show ? localized('Masquer', 'Hide') : localized('Afficher', 'Show');
            toggle.setAttribute('aria-pressed', String(show));
        });
        input.after(toggle);
        window.addEventListener('pagehide', () => {
            input.type = 'password';
            toggle.textContent = localized('Afficher', 'Show');
            toggle.setAttribute('aria-pressed', 'false');
        });
    }
    field.addEventListener('input', update);
    field.addEventListener('change', update);
    window.addEventListener('pageshow', update);
    update();
}
