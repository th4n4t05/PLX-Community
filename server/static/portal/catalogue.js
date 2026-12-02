'use strict';
for (const select of document.querySelectorAll('select[data-auto-submit]')) {
    select.addEventListener('change', () => select.form.requestSubmit());
}
