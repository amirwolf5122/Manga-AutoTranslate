package com.amirwolf.mangacloud;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.URI;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.Semaphore;
import javax.net.ssl.HttpsURLConnection;

/** Public catalogue requests only. No WebView session or caller headers. */
final class SourceNetwork {
    private static final Set<String> HOSTS = new HashSet<>(Arrays.asList(
        "api.mangadex.org", "mangadex.org", "comix.li", "weebcentral.com",
        "asurascans.com", "mangapill.com", "xcomic.me", "mangafire.to",
        "www.mgeko.cc", "1manga.co", "achymanga.online", "aethonwebcomics.com",
        "asmotoon.com", "asterscans.com", "assortedscans.com"));
    private static final int LIMIT = 6 * 1024 * 1024;
    private static final Semaphore SLOTS = new Semaphore(4);

    static boolean allowed(URI uri) {
        return "https".equals(uri.getScheme()) && HOSTS.contains(uri.getHost())
            && uri.getHost().equals(uri.getRawAuthority()) && uri.getRawFragment() == null
            && uri.toString().length() <= 3072;
    }

    static byte[] read(String raw) throws IOException {
        URI uri = URI.create(raw);
        if (!allowed(uri) || !SLOTS.tryAcquire()) throw new IOException();
        try {
            // Use the phone's resolver, TLS trust store and network selection.
            // Never forward the loopback secret to a source or follow redirects.
            for (InetAddress ip : InetAddress.getAllByName(uri.getHost())) {
                if (ip.isLoopbackAddress() || ip.isSiteLocalAddress() || ip.isLinkLocalAddress()
                        || ip.isAnyLocalAddress() || ip.isMulticastAddress()
                        || (ip.getAddress().length == 16 && (ip.getAddress()[0] & 254) == 252))
                    throw new IOException();
            }
            HttpsURLConnection c = (HttpsURLConnection) uri.toURL().openConnection();
            try {
                c.setInstanceFollowRedirects(false);
                c.setConnectTimeout(5000);
                c.setReadTimeout(8000);
                c.setUseCaches(false);
                c.setRequestProperty("Accept", "text/html,application/json");
                if ("weebcentral.com".equals(uri.getHost())) c.setRequestProperty("HX-Request", "true");
                if (c.getResponseCode() != 200 || c.getContentLengthLong() > LIMIT) throw new IOException();
                String mime = c.getContentType();
                if (mime == null || !mime.toLowerCase(Locale.ROOT).split(";", 2)[0].trim()
                        .matches("text/(html|plain)|application/(json|xhtml[+]xml)")) throw new IOException();
                try (InputStream in = c.getInputStream()) {
                    ByteArrayOutputStream buf = new ByteArrayOutputStream();
                    byte[] chunk = new byte[16384];
                    for (int n; (n = in.read(chunk)) != -1;) {
                        if (buf.size() + n > LIMIT) throw new IOException();
                        buf.write(chunk, 0, n);
                    }
                    return buf.toByteArray();
                }
            } finally { c.disconnect(); }
        } finally { SLOTS.release(); }
    }
}
