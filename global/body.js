(function () {
  'use strict';

  var menuBtn = document.getElementById('site-menu-btn');
  var drawer = document.getElementById('site-nav-drawer');
  var backdrop = document.getElementById('site-nav-backdrop');
  var closeBtn = document.getElementById('site-nav-close');
  if (!menuBtn || !drawer || !backdrop) return;

  var prevOverflow = '';
  var isOpen = false;

  function setDrawerOpen(open, restoreFocus) {
    isOpen = Boolean(open);
    drawer.classList.toggle('is-open', isOpen);
    backdrop.classList.toggle('is-open', isOpen);
    menuBtn.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
    drawer.setAttribute('aria-hidden', isOpen ? 'false' : 'true');
    backdrop.setAttribute('aria-hidden', isOpen ? 'false' : 'true');

    if (isOpen) {
      prevOverflow = document.body.style.overflow;
      document.body.style.overflow = 'hidden';
      if (closeBtn) closeBtn.focus();
    } else {
      document.body.style.overflow = prevOverflow;
      if (restoreFocus) menuBtn.focus();
    }
  }

  menuBtn.addEventListener('click', function () {
    setDrawerOpen(!isOpen, false);
  });

  if (closeBtn) {
    closeBtn.addEventListener('click', function () {
      setDrawerOpen(false, true);
    });
  }

  backdrop.addEventListener('click', function () {
    setDrawerOpen(false, true);
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && isOpen) {
      setDrawerOpen(false, true);
    }
  });

  var currentPath = (window.location.pathname || '/').replace(/\/+$/, '') || '/';
  var currentHash = window.location.hash || '';
  var links = drawer.querySelectorAll('.site-nav-link');
  for (var i = 0; i < links.length; i++) {
    var link = links[i];
    try {
      var parsed = new URL(link.href, window.location.origin);
      var linkPath = parsed.pathname.replace(/\/+$/, '') || '/';
      if (linkPath === currentPath && !parsed.hash && !currentHash) {
        link.classList.add('is-active');
        link.setAttribute('aria-current', 'page');
      }
    } catch (e) {}
    link.addEventListener('click', function () {
      setDrawerOpen(false, false);
    });
  }
})();
