const path = require('path');

module.exports = {
  webpack: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
    configure: (webpackConfig) => {
      // Production build optimizations
      if (process.env.NODE_ENV === 'production') {
        // Reduce bundle size
        webpackConfig.optimization = {
          ...webpackConfig.optimization,
          splitChunks: {
            chunks: 'all',
            cacheGroups: {
              vendor: {
                test: /[\\/]node_modules[\\/]/,
                name: 'vendors',
                priority: 10,
              },
            },
          },
        };
      }
      
      // Disable hot reload in production
      if (process.env.DISABLE_HOT_RELOAD === 'true' || process.env.NODE_ENV === 'production') {
        webpackConfig.plugins = webpackConfig.plugins.filter(plugin => {
          return !(plugin.constructor.name === 'HotModuleReplacementPlugin');
        });
        webpackConfig.watch = false;
      }
      
      return webpackConfig;
    },
  },
  // Increase memory for build
  style: {
    postcss: {
      mode: 'extends',
    },
  },
};