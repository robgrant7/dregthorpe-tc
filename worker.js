/**
 * Dregthorpe Town Council — Main Cloudflare Worker
 *
 * Serves static site assets via env.ASSETS.
 */

export default {
  async fetch(request, env) {
    return env.ASSETS.fetch(request);
  },
};
