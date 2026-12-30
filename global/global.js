function onReady(fn) {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', fn, { once: true });
  } else {
    fn();
  }
}

function copyTextToClipboard(text) {
  var value = String(text || '');
  if (!value) return Promise.reject(new Error('Nothing to copy.'));
  if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
    return navigator.clipboard.writeText(value);
  }
  return new Promise(function (resolve, reject) {
    try {
      var ta = document.createElement('textarea');
      ta.value = value;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      if (ok) resolve();
      else reject(new Error('Copy command failed.'));
    } catch (err) {
      reject(err);
    }
  });
}

onReady(function () {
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
});

onReady(function () {
  var copyButtons = document.querySelectorAll('[data-copy-text]');
  var copyStatusEl = document.getElementById('bb-copy-status');
  copyButtons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var text = btn.getAttribute('data-copy-text') || '';
      if (!text) return;
      var labelSpan = btn.querySelector('span');
      var originalLabel = btn.getAttribute('data-original-label') || (labelSpan ? labelSpan.textContent : '');
      if (!btn.getAttribute('data-original-label')) {
        btn.setAttribute('data-original-label', originalLabel);
      }

      copyTextToClipboard(text)
        .then(function () {
          if (labelSpan) labelSpan.textContent = 'Copied';
          if (copyStatusEl) copyStatusEl.textContent = 'Copied command: ' + text;
          clearTimeout(btn._copyTimer);
          btn._copyTimer = setTimeout(function () {
            if (labelSpan) labelSpan.textContent = originalLabel;
          }, 1800);
        })
        .catch(function () {
          if (copyStatusEl) {
            copyStatusEl.textContent = 'Copy unavailable in this browser. Please select and copy manually.';
          }
        });
    });
  });
});
