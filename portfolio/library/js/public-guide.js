(() => {
  const drawer = document.querySelector('[data-public-guide]');
  if (!drawer) return;

  const scrim = document.querySelector('[data-public-guide-scrim]');
  const openers = [...document.querySelectorAll('[data-public-guide-open]')];
  const closers = [...document.querySelectorAll('[data-public-guide-close]')];
  let lastFocused = null;
  let inactive = [];
  const setOpen = (open) => {
    openers.forEach(button => button.setAttribute('aria-expanded', String(open)));
    drawer.inert = !open;
    if (open) {
      inactive = [...document.body.children].filter(el =>
        !el.inert && el !== drawer && el !== scrim && el.tagName !== 'SCRIPT');
      inactive.forEach(el => { el.inert = true; });
    } else {
      inactive.forEach(el => { el.inert = false; });
      inactive = [];
    }
  };

  const closeGuide = () => {
    setOpen(false);
    drawer.classList.remove('is-open');
    drawer.setAttribute('aria-hidden', 'true');
    if (scrim) scrim.hidden = true;
    document.body.classList.remove('public-guide-open');
    if (lastFocused && typeof lastFocused.focus === 'function') lastFocused.focus();
  };

  const openGuide = (event) => {
    lastFocused = event?.currentTarget || document.activeElement;
    setOpen(true);
    drawer.classList.add('is-open');
    drawer.setAttribute('aria-hidden', 'false');
    if (scrim) scrim.hidden = false;
    document.body.classList.add('public-guide-open');
    const closeButton = drawer.querySelector('[data-public-guide-close]');
    if (closeButton) closeButton.focus();
  };

  openers.forEach((button) => button.addEventListener('click', openGuide));
  closers.forEach((button) => button.addEventListener('click', closeGuide));
  if (scrim) scrim.addEventListener('click', closeGuide);

  document.addEventListener('keydown', (event) => {
    if (!drawer.classList.contains('is-open')) return;
    if (event.key === 'Escape') closeGuide();
    if (event.key === 'Tab') {
      const controls = [...drawer.querySelectorAll('button:not(:disabled), a[href], [tabindex="0"]')];
      const end = event.shiftKey ? controls[0] : controls.at(-1);
      if (document.activeElement === end) {
        event.preventDefault();
        (event.shiftKey ? controls.at(-1) : controls[0]).focus();
      }
    }
  });
})();
