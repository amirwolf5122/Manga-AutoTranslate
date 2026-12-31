package com.amirwolf.mangacloud;

import android.app.Activity;
import android.app.DownloadManager;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.os.Build;
import android.provider.Settings;
import androidx.core.content.FileProvider;
import java.util.Arrays;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.webkit.*;
import android.widget.Toast;
import java.io.*;
import org.json.JSONObject;

public class MainActivity extends Activity {
    private WebView web;
    private volatile Process controller;
    private ValueCallback<Uri[]> picker;
    private volatile String home;

    @Override public void onCreate(Bundle bundle) {
        super.onCreate(bundle);
        web=new WebView(this);
        setContentView(web);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web,true);
        web.setWebViewClient(new WebViewClient(){
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                // Only the authenticated local shell can read a response. The
                // embedded site receives parsed titles and chapter data only.
                String local = home;
                if (local == null || request.isForMainFrame() || !"GET".equals(request.getMethod())
                        || !request.getUrl().toString().startsWith(local.substring(0, local.indexOf('#')) + "device-source?"))
                    return null;
                String key = local.substring(local.indexOf('#') + 1);
                boolean authorized = false;
                for (java.util.Map.Entry<String,String> h : request.getRequestHeaders().entrySet()) {
                    if ("X-Cloud".equalsIgnoreCase(h.getKey()) && key.equals(h.getValue())) authorized = true;
                }
                if (!authorized) return null;
                try {
                    byte[] body = SourceNetwork.read(request.getUrl().getQueryParameter("url"));
                    java.util.Map<String,String> headers = new java.util.HashMap<>();
                    headers.put("Cache-Control", "no-store");
                    headers.put("X-Content-Type-Options", "nosniff");
                    return new WebResourceResponse("text/plain", "utf-8", 200, "OK", headers, new ByteArrayInputStream(body));
                } catch (IOException | RuntimeException unavailable) {
                    // Let the shell try its local Go transport.
                    return null;
                }
            }
            @Override public void onPageFinished(WebView w,String url){
                // Prefill only the local link prompt. Never auto-trust a deep link.
                if(home==null || !home.equals(w.getUrl()))return;
                Intent start=getIntent();
                Uri uri=start.getData();
                if(!Intent.ACTION_VIEW.equals(start.getAction()) || uri==null || !uri.isHierarchical()
                    || !"mangacloud".equals(uri.getScheme()) || !"sources".equals(uri.getHost())
                    || !"/open".equals(uri.getPath()))return;
                String raw=uri.getQueryParameter("url");
                if(raw==null || raw.length()>2048 || !raw.startsWith("https://"))return;
                Uri dest=Uri.parse(raw);
                if(dest.getHost()==null || dest.getUserInfo()!=null || dest.getQuery()!=null || dest.getFragment()!=null)return;
                start.setData(null);
                w.evaluateJavascript("window.cloudOfferLink("+JSONObject.quote(raw)+")",null);
            }
            public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){
                if(!r.isForMainFrame())return false;
                Uri uri=r.getUrl();
                if(uri.toString().equals(home))return false;
                if ("mangacloud://install".equals(uri.toString())) {
                    if (r.hasGesture() && home!=null && home.equals(w.getUrl())) installUpdate(true);
                    return true;
                }
                if(!"https".equals(uri.getScheme()))return true;
                try{
                    if("github.com".equals(uri.getHost()) && uri.getUserInfo()==null && uri.getPort()==-1 &&
                       ("/login/device".equals(uri.getPath()) || uri.getPath().matches("/[A-Za-z0-9-]+/[A-Za-z0-9._-]+/actions(/runs/[0-9]+)?"))){
                        startActivity(new Intent(Intent.ACTION_VIEW,uri));
                    }else{
                        Intent it=new Intent(MainActivity.this,BrowserActivity.class);
                        it.putExtra(BrowserActivity.EXTRA_URL,uri.toString());
                        startActivityForResult(it,3);
                    }
                }catch(Exception e){notice("browserError", "Could not open the browser.");}
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient(){
            public boolean onShowFileChooser(WebView w,ValueCallback<Uri[]> cb,FileChooserParams params){
                if(picker!=null)picker.onReceiveValue(null);
                picker=cb;
                try{
                    Intent it=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE);
                    it.setType("*/*");it.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
                    startActivityForResult(it,2);
                }catch(Exception e){picker=null;cb.onReceiveValue(null);}
                return true;
            }
        });
        web.setDownloadListener((url,ua,cd,mime,length)->{
            if(!url.startsWith("https://"))return;
            try{
                String file=URLUtil.guessFileName(url,cd,mime).replaceAll("[/\\\\]","_");
                DownloadManager.Request req=new DownloadManager.Request(Uri.parse(url));
                req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS,file);
                req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                getSystemService(DownloadManager.class).enqueue(req);
            }catch(Exception e){notice("downloadError", "File download failed.");}
        });
        new Thread(()->{
            try{
                ProcessBuilder pb=new ProcessBuilder(getApplicationInfo().nativeLibraryDir+"/libcloud.so");
                pb.environment().put("HOME",getFilesDir().getAbsolutePath());
                pb.environment().put("TMPDIR",getCacheDir().getAbsolutePath());
                pb.environment().put("XDG_CONFIG_HOME",getFilesDir().getAbsolutePath());
                controller=pb.start();
                try(BufferedReader br=new BufferedReader(new InputStreamReader(controller.getInputStream()))){
                    String link=br.readLine();
                    if(link==null||!link.matches("http://127[.]0[.]0[.]1:[0-9]+/#[a-f0-9]{64}"))throw new IOException();
                    runOnUiThread(()->{
                        if(isDestroyed()){controller.destroy();return;}
                        home=link;web.loadUrl(home);
                    });
                }
            }catch(Exception e){runOnUiThread(()->notice("bootError", "Manga Cloud could not start."));}
        }).start();
    }
    @SuppressWarnings("deprecation")
    private Signature[] signatures(PackageInfo info) {
        if (Build.VERSION.SDK_INT >= 28) {
            return info.signingInfo == null ? null : info.signingInfo.getApkContentsSigners();
        }
        return info.signatures;
    }

    private boolean installing;
    @SuppressWarnings("deprecation")
    private void installUpdate(boolean canAsk) {
        if (installing) return;
        installing = true;
        new Thread(() -> {
            File apk = new File(getCacheDir(), "cloud-update/MangaCloud.apk");
            try {
                PackageManager pm = getPackageManager();
                int flags = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
                PackageInfo installed = pm.getPackageInfo(getPackageName(), flags);
                PackageInfo next = pm.getPackageArchiveInfo(apk.getAbsolutePath(), flags);
                Signature[] current = signatures(installed);
                if (next == null || !getPackageName().equals(next.packageName)
                        || next.versionCode <= installed.versionCode || current == null
                        || current.length == 0 || !Arrays.equals(current, signatures(next))) {
                    throw new SecurityException();
                }
                runOnUiThread(() -> {
                    installing = false;
                    if (isFinishing() || isDestroyed()) return;
                    try {
                        if (Build.VERSION.SDK_INT >= 26 && !pm.canRequestPackageInstalls()) {
                            if (canAsk) {
                                notice("allowInstall", "Allow installation to install the update.");
                                startActivityForResult(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                    Uri.parse("package:" + getPackageName())), 4);
                            } else notice("deniedInstall", "Installation permission was denied.");
                            return;
                        }
                        Uri uri = FileProvider.getUriForFile(this, getPackageName() + ".updates", apk);
                        startActivity(new Intent(Intent.ACTION_VIEW)
                            .setDataAndType(uri, "application/vnd.android.package-archive")
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
                    } catch (Exception e) { notice("installerError", "Could not open the Android installer."); }
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    installing = false;
                    notice("badPackage", "The package version or signature does not match the installed Manga Cloud app.");
                });
            }
        }).start();
    }

    private void notice(String key, String fallback) {
        if (isFinishing() || isDestroyed()) return;
        // Only ask the local launcher for text. Never expose a Java interface to web frames.
        if (home == null || !home.equals(web.getUrl())) {
            Toast.makeText(this, fallback, Toast.LENGTH_LONG).show();
            return;
        }
        web.evaluateJavascript("typeof t==='function'?t("+JSONObject.quote(key)+"):null", value -> {
            String text = fallback;
            try {
                Object localized = new org.json.JSONTokener(value).nextValue();
                if (localized instanceof String && !((String) localized).isEmpty()) text = (String) localized;
            } catch (Exception ignored) {}
            if (!isFinishing() && !isDestroyed()) Toast.makeText(this, text, Toast.LENGTH_LONG).show();
        });
    }
    @Override protected void onActivityResult(int req,int result,Intent data){
        super.onActivityResult(req,result,data);
        if(req==4){installUpdate(false);return;}
        if(req==2&&picker!=null){
            Uri[] files=null;
            if(result==RESULT_OK&&data!=null){
                if(data.getClipData()!=null){
                    files=new Uri[data.getClipData().getItemCount()];
                    for(int i=0;i<files.length;i++)files[i]=data.getClipData().getItemAt(i).getUri();
                }else files=WebChromeClient.FileChooserParams.parseResult(result,data);
            }
            picker.onReceiveValue(files);picker=null;
        }else if(req==3&&result==RESULT_OK&&data!=null&&home!=null&&home.equals(web.getUrl())){
            String links=data.getStringExtra(BrowserActivity.EXTRA_LINKS);
            if(links!=null)web.evaluateJavascript("window.cloudLinks("+JSONObject.quote(links)+")",null);
        }
    }
    @Override public void onBackPressed(){
        web.evaluateJavascript("typeof window.cloudBack==='function' && window.cloudBack()",
            value->{if(!"true".equals(value))finish();});
    }
    @Override protected void onDestroy(){
        if(controller!=null)controller.destroy();
        web.destroy();super.onDestroy();
    }
}
