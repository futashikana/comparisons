// login_backend.js
// Shared auth logic for login.html, signup.html, and dashboard pages

const API_BASE = '/api';
const GOOGLE_CLIENT_ID = "75087933683-s5so198alkfphrc728rtjuqucggemhp0.apps.googleusercontent.com";
// Redirect back to login.html so it can handle the ?code= callback
const GOOGLE_REDIRECT_URI = window.location.origin + "/src/account_pages/login.html";

function getCsrfToken() {
    const match = document.cookie.match(/csrf_access_token=([^;]+)/);
    return match ? match[1] : '';
}

async function apiFetch(path, options = {}) {
    const isGet = !options.method || options.method === 'GET';
    const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
    if (!isGet) {
        headers['X-CSRF-TOKEN'] = getCsrfToken();
    }
    return fetch(API_BASE + path, {
        ...options,
        headers,
        credentials: 'include',
    });
}

// Check if already logged in via JWT cookie — call this on login/signup pages
// Returns username if logged in, null if not
async function checkExistingSession() {
    // If we just logged out, don't auto-login
    if (new URLSearchParams(window.location.search).get('loggedout')) return null;
    try {
        const r = await fetch('/api/auth/check', { credentials: 'include' });
        if (r.ok) {
            const data = await r.json();
            if (data.status === 'success') {
                sessionStorage.setItem('currentUser', data.username);
                return data.username;
            }
        }
    } catch (e) {
        // Not logged in or network error
    }
    return null;
}

// Login — returns true on success, false on bad credentials
async function login(username, password) {
    const r = await apiFetch('/user/login', {
        method: 'POST',
        body: JSON.stringify({ username, password })
    });
    const res = await r.json();
    if (res.status === 'success') {
        sessionStorage.setItem('currentUser', username);
        return true;
    }
    return false;
}

// Signup — returns "success", "Username already exists.", or "Password does not meet requirements."
async function create_account(username, password) {
    if (password.length < 8) {
        return "Password does not meet requirements.";
    }
    const r = await apiFetch('/user/create', {
        method: 'POST',
        body: JSON.stringify({ username, password })
    });
    const res = await r.json();
    if (res.status === 'success') {
        sessionStorage.setItem('currentUser', username);
        return 'success';
    }
    if (res.msg && res.msg.toLowerCase().includes('exist')) {
        return 'Username already exists.';
    }
    return 'Password does not meet requirements.';
}

// Logout — clears cookies server-side and sessionStorage
async function logout() {
    try {
        await apiFetch('/user/logout', { method: 'POST' });
    } catch (e) {
        // Continue even if request fails
    }
    sessionStorage.removeItem('currentUser');
    // Clear cookies at every possible path
    const cookieNames = ['access_token_cookie', 'refresh_token_cookie', 'csrf_access_token', 'csrf_refresh_token'];
    const paths = ['/', '/api', '/src'];
    cookieNames.forEach(name => {
        paths.forEach(path => {
            document.cookie = `${name}=; Max-Age=0; path=${path}; SameSite=Strict`;
        });
    });
}

// Google OAuth — redirect to Google
function startGoogleLogin() {
    const params = new URLSearchParams({
        client_id: GOOGLE_CLIENT_ID,
        redirect_uri: GOOGLE_REDIRECT_URI,
        response_type: 'code',
        scope: 'openid email profile',
        access_type: 'offline',
        prompt: 'select_account'
    });
    window.location.href = `https://accounts.google.com/o/oauth2/v2/auth?${params}`;
}

// Call this on the login page to handle Google OAuth callback code in URL
// Returns username on success, null if no code or error
async function handleGoogleCallback() {
    const params = new URLSearchParams(window.location.search);
    const code = params.get('code');
    if (!code) return null;

    // Clean the code from URL without reloading
    window.history.replaceState({}, document.title, window.location.pathname);

    try {
        const r = await fetch('/api/auth/google/callback', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            body: JSON.stringify({ code })
        });
        const res = await r.json();
        if (res.status === 'success') {
            sessionStorage.setItem('currentUser', res.username);
            return res.username;
        }
    } catch (e) {
        console.error('Google callback error:', e);
    }
    return null;
}

// requireLogin — checks sessionStorage first, then verifies JWT cookie with server
// Redirects to login if not authenticated, returns username if ok
async function requireLogin() {
    // Fast path: sessionStorage still has the user from this session
    const cached = sessionStorage.getItem('currentUser');
    if (cached) return cached;

    // Slow path: check JWT cookie (handles page refresh / new tab)
    const user = await checkExistingSession();
    if (user) return user;

    // Not logged in
    window.location.href = '../account_pages/login.html';
    return null;
}