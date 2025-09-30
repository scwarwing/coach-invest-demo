// Global theme colors matching Robinhood's design
export const theme = {
  colors: {
    // Primary colors
    primary: '#00D09C', // Robinhood green
    primaryDark: '#00B085',
    primaryLight: '#1AE5B3',

    // Background colors
    background: '#0D0F14', // Dark background
    backgroundSecondary: '#1C1E23',
    backgroundTertiary: '#2A2D33',

    // Text colors
    textPrimary: '#FFFFFF',
    textSecondary: '#B3B3B3',
    textMuted: '#808080',

    // Status colors
    success: '#00D09C',
    error: '#FF5733',
    warning: '#FFB627',

    // Chart colors
    gain: '#00D09C',
    loss: '#FF5733',
    neutral: '#B3B3B3',

    // Border colors
    border: '#2A2D33',
    borderLight: '#404040',

    // Card colors
    cardBackground: '#1A1D23',
    cardHover: '#1F2329',
  },

  typography: {
    fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Roboto', sans-serif",
    sizes: {
      xs: '0.75rem', // 12px
      sm: '0.875rem', // 14px
      base: '1rem', // 16px
      lg: '1.125rem', // 18px
      xl: '1.25rem', // 20px
      '2xl': '1.5rem', // 24px
      '3xl': '1.875rem', // 30px
      '4xl': '2.25rem', // 36px
    },
    weights: {
      light: 300,
      normal: 400,
      medium: 500,
      semibold: 600,
      bold: 700,
    },
  },

  spacing: {
    xs: '0.25rem', // 4px
    sm: '0.5rem', // 8px
    md: '0.75rem', // 12px
    lg: '1rem', // 16px
    xl: '1.5rem', // 24px
    '2xl': '2rem', // 32px
    '3xl': '3rem', // 48px
    '4xl': '4rem', // 64px
  },

  borderRadius: {
    sm: '0.25rem', // 4px
    md: '0.5rem', // 8px
    lg: '0.75rem', // 12px
    xl: '1rem', // 16px
    full: '9999px',
  },

  shadows: {
    sm: '0 1px 2px 0 rgba(0, 0, 0, 0.3)',
    md: '0 4px 6px -1px rgba(0, 0, 0, 0.3), 0 2px 4px -1px rgba(0, 0, 0, 0.2)',
    lg: '0 10px 15px -3px rgba(0, 0, 0, 0.3), 0 4px 6px -2px rgba(0, 0, 0, 0.2)',
    xl: '0 20px 25px -5px rgba(0, 0, 0, 0.3), 0 10px 10px -5px rgba(0, 0, 0, 0.2)',
  },

  breakpoints: {
    sm: '640px',
    md: '768px',
    lg: '1024px',
    xl: '1280px',
    '2xl': '1536px',
  },
};
