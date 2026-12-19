/** Tailwind config — tokens derived from DESIGN.md (Cohere 2026 system).
 *  Kept in sync with the theme block that previously lived inline in
 *  app/templates/base.html. Compiled to app/static/css/tailwind.css via
 *  `npm run build:css` (see package.json).
 *
 *  Dark mode: class-based (`darkMode: 'class'`) — a `dark` class on <html>
 *  toggled by the theme switch. Night palette below is a deep green-black
 *  profile consistent with the DESIGN.md dark bands. */
module.exports = {
    darkMode: 'class',
    content: [
        './app/templates/**/*.html',
        './app/static/js/**/*.js',
    ],
    theme: {
        extend: {
            colors: {
                canvas: '#ffffff',
                ink: '#212121',
                muted: '#93939f',
                slate: '#75758a',
                stone: '#eeece7',
                'deep-green': '#003c33',
                navy: '#071829',
                'pale-green': '#edfce9',
                'pale-blue': '#f1f5ff',
                hairline: '#d9d9dd',
                'border-light': '#e5e7eb',
                'card-border': '#f2f2f2',
                primary: '#17171c',
                'primary-light': '#2c2c33',
                coral: '#ff7759',
                'coral-soft': '#ffad9b',
                'focus-blue': '#4c6ee6',
                'form-focus': '#9b60aa',
                error: '#b30000',
                // Dark-mode palette (deep green-black, per DESIGN.md dark bands)
                night: '#0b0f0e',
                'night-soft': '#121816',
                'night-raised': '#1a211e',
                'night-hairline': '#26302c',
                'night-ink': '#e9efec',
                'night-muted': '#93a09a',
            },
            fontFamily: {
                display: ['"Space Grotesk"', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
                sans: ['Inter', 'Arial', 'ui-sans-serif', 'system-ui', 'sans-serif'],
            },
            borderRadius: {
                xs: '4px',
                sm: '8px',
                md: '16px',
                lg: '22px',
                xl: '30px',
                pill: '32px',
            },
            letterSpacing: {
                mono: '0.28px',
            },
        },
    },
    plugins: [],
};
