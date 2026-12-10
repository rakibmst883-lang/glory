/* ========== Tab Switch ========== */
const tabsEl     = document.querySelector('.tabs');
const tabSignin  = document.getElementById('tab-signin');
const tabSignup  = document.getElementById('tab-signup');
const signinForm = document.getElementById('signin-form');
const signupForm = document.getElementById('signup-form');

function showTab(which) {
    const isSignin = which === 'signin';
    tabSignin.classList.toggle('active', isSignin);
    tabSignup.classList.toggle('active', !isSignin);
    tabsEl.classList.toggle('signup', !isSignin);
    signinForm.hidden = !isSignin;
    signupForm.hidden = isSignin;
}

tabSignin.onclick = () => showTab('signin');
tabSignup.onclick = () => showTab('signup');

/* ========== Password Eye Toggle ========== */
document.querySelectorAll('.eye-btn').forEach(btn => {
    btn.onclick = () => {
        const input = document.getElementById(btn.dataset.target);
        const showing = input.type === 'text';
        input.type = showing ? 'password' : 'text';
        btn.classList.toggle('show', !showing);
        btn.textContent = showing ? '👁' : '🙈';
    };
});

/* ========== Password Strength ========== */
const pwInput    = document.getElementById('signup-password');
const strengthBar = document.querySelector('#pw-strength .strength-bar span');
const strengthLbl = document.querySelector('#pw-strength .strength-label');

pwInput.addEventListener('input', () => {
    const v = pwInput.value;
    let score = 0;
    if (v.length >= 6) score++;
    if (v.length >= 10) score++;
    if (/[A-Z]/.test(v) && /[a-z]/.test(v)) score++;
    if (/\d/.test(v)) score++;
    if (/[^A-Za-z0-9]/.test(v)) score++;

    const colors = ['#ff5470', '#ff8c42', '#ffd166', '#22d3ee', '#22d3a5'];
    const labels = ['Too weak', 'Weak', 'Fair', 'Good', 'Strong'];
    const pct    = [15, 35, 55, 78, 100];

    if (!v) {
        strengthBar.style.width = '0%';
        strengthLbl.textContent = 'Password strength';
        strengthLbl.style.color = '';
        return;
    }
    const idx = Math.min(score, 4);
    strengthBar.style.width = pct[idx] + '%';
    strengthBar.style.background = colors[idx];
    strengthLbl.textContent = labels[idx];
    strengthLbl.style.color = colors[idx];
});

/* ========== Helpers ========== */
function setMsg(el, text, type = '') {
    el.textContent = text;
    el.className = 'msg' + (type ? ' ' + type : '');
}

function loading(btn, on) {
    btn.classList.toggle('loading', on);
    btn.disabled = on;
}

/* ========== Sign In ========== */
signinForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const msg = document.getElementById('signin-msg');
    const btn = signinForm.querySelector('.primary-btn');
    setMsg(msg, '');
    loading(btn, true);

    try {
        const res = await fetch('/api/auth/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                email: document.getElementById('signin-email').value.trim(),
                password: document.getElementById('signin-password').value
            })
        });
        const data = await res.json();

        if (data.ok) {
            setMsg(msg, '✓ Welcome back! Redirecting...', 'success');
            setTimeout(() => location.href = '/', 550);
        } else {
            setMsg(msg, data.error || 'Login failed', 'error');
            loading(btn, false);
        }
    } catch {
        setMsg(msg, 'Connection error', 'error');
        loading(btn, false);
    }
});

/* ========== Sign Up ========== */
signupForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const msg = document.getElementById('signup-msg');
    const btn = signupForm.querySelector('.primary-btn');
    setMsg(msg, '');

    const p1 = document.getElementById('signup-password').value;
    const p2 = document.getElementById('signup-confirm').value;

    if (p1.length < 6) { setMsg(msg, 'Password min 6 characters', 'error'); return; }
    if (p1 !== p2)     { setMsg(msg, 'Passwords do not match', 'error'); return; }

    loading(btn, true);
    try {
        const res = await fetch('/api/auth/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                email: document.getElementById('signup-email').value.trim(),
                password: p1
            })
        });
        const data = await res.json();

        if (data.ok) {
            setMsg(msg, '✓ Account created! Signing in...', 'success');
            setTimeout(() => location.href = '/', 700);
        } else {
            setMsg(msg, data.error || 'Signup failed', 'error');
            loading(btn, false);
        }
    } catch {
        setMsg(msg, 'Connection error', 'error');
        loading(btn, false);
    }
});

/* ========== Particles ========== */
(function makeParticles() {
    const host = document.getElementById('particles');
    if (!host) return;
    const count = window.innerWidth < 600 ? 18 : 35;
    for (let i = 0; i < count; i++) {
        const p = document.createElement('span');
        p.className = 'particle';
        p.style.left = Math.random() * 100 + '%';
        p.style.bottom = '-10px';
        p.style.animationDuration = (8 + Math.random() * 12) + 's';
        p.style.animationDelay = (Math.random() * 10) + 's';
        p.style.opacity = 0.3 + Math.random() * 0.7;
        p.style.transform = `scale(${0.5 + Math.random()})`;
        host.appendChild(p);
    }
})();