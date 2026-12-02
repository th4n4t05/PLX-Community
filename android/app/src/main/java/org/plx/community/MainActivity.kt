package org.plx.community

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.Editable
import android.text.TextWatcher
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.*
import android.widget.*
import org.json.JSONObject
import org.json.JSONArray
import java.io.File
import java.util.concurrent.Executors

class MainActivity:Activity(){
    private val worker=Executors.newSingleThreadExecutor()
    private val ui=Handler(Looper.getMainLooper())
    private lateinit var cache:CatalogCache
    private lateinit var posters:PosterStore
    private lateinit var web:WebView
    private lateinit var native:LinearLayout
    private lateinit var header:LinearLayout
    private lateinit var status:TextView
    private lateinit var avatar:ImageView
    private lateinit var initials:TextView
    private lateinit var bell:TextView
    private lateinit var nav:TextView
    private lateinit var grid:GridView
    private lateinit var countLabel:TextView
    private lateinit var prevPage:TextView
    private lateinit var nextPage:TextView
    private lateinit var prefs:android.content.SharedPreferences
    private var chooser:ValueCallback<Array<Uri>>?=null
    private var busy=false
    private var refreshQueued=false
    private val foregroundTick=object:Runnable{override fun run(){if(!isDestroyed){if((signedIn||offline)&&!busy)refresh(false);ui.postDelayed(this,60_000)}}}
    private var updateBusy=false
    private var authEpoch=0
    private var screenEpoch=0
    private var pageEpoch=0
    private var signedIn=false
    private var offline=false
    private var isAdmin=false
    private var username=""
    private var profile:JSONObject?=null
    private var lastAttempt=0L
    private var releaseChecked=false
    private var current="Catalogue"
    private var authWeb=false
    private var query=""
    private var categoryKey=""
    private var pageNumber=1
    private var pageSize=40
    private var pageCount=1
    private var gridMode=true
    private var lastStamp:String?=null
    private var unreadCount=0
    private var displayedAvatarKey=""
    private val categories:List<String> get()=listOf(getString(R.string.native_cat_all),getString(R.string.native_cat_films),getString(R.string.native_cat_series),getString(R.string.native_cat_anime),getString(R.string.native_cat_manga))
    private val keys=listOf("","films","series","anime","manga")
    private val bg=Color.rgb(16,22,32)
    private val panel=Color.rgb(24,36,49)
    private val line=Color.rgb(53,78,94)
    private val mint=Color.rgb(140,226,209)
    private val ink=Color.rgb(231,239,244)
    private val muted=Color.rgb(170,186,198)
    private fun screenLabel(name:String):String=when(name){
        "Accueil"->getString(R.string.native_home)
        "Catalogue"->getString(R.string.native_catalogue)
        "Nouveautés"->getString(R.string.native_new)
        "Suppressions"->getString(R.string.native_removed)
        "Historique"->getString(R.string.native_history)
        "Mes demandes"->getString(R.string.native_my_requests)
        "Communauté"->getString(R.string.native_community)
        "Demande"->getString(R.string.native_request)
        "Nouvelle demande"->getString(R.string.native_new_request)
        "Mon compte"->getString(R.string.native_account)
        "Avatars"->getString(R.string.native_avatars)
        "Notifications"->getString(R.string.native_notifications)
        "Paramètres"->getString(R.string.native_settings)
        "Administration"->getString(R.string.native_admin)
        "Déconnexion"->getString(R.string.native_logout)
        else->name
    }
    private fun displayDate(value:String?)=localDate(value,resources.configuration.locales[0])
    private fun dp(n:Int)=(n*resources.displayMetrics.density+0.5f).toInt()
    private fun trusted(uri:Uri):Boolean=trustedUrl(uri.toString(), HOST)
    private fun shape(color:Int,stroke:Int=line,radius:Int=12)=GradientDrawable().apply{setColor(color);cornerRadius=dp(radius).toFloat();if(stroke!=Color.TRANSPARENT)setStroke(dp(1),stroke)}
    private fun text(value:String,size:Float=15f,color:Int=ink,bold:Boolean=false)=TextView(this).apply{text=value;textSize=size;setTextColor(color);if(bold)setTypeface(null,Typeface.BOLD);gravity=Gravity.CENTER_VERTICAL}
    private fun column()=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}
    private fun row()=LinearLayout(this).apply{orientation=LinearLayout.HORIZONTAL;gravity=Gravity.CENTER_VERTICAL}
    private fun button(label:String,action:()->Unit,selected:Boolean=false)=text(label,14f,if(selected)bg else mint,true).apply{gravity=Gravity.CENTER;minHeight=dp(44);setPadding(dp(9),dp(6),dp(9),dp(6));background=shape(if(selected)mint else panel,if(selected)mint else line,10);isClickable=true;isFocusable=true;isSelected=selected;accessibilityDelegate=object:View.AccessibilityDelegate(){override fun onInitializeAccessibilityNodeInfo(host:View,info:android.view.accessibility.AccessibilityNodeInfo){super.onInitializeAccessibilityNodeInfo(host,info);info.className=Button::class.java.name}};setOnClickListener{action()}}
    private fun field(hint:String,value:String="")=EditText(this).apply{this.hint=hint;setText(value);setTextColor(ink);setHintTextColor(muted);textSize=15f;setSingleLine(true);setPadding(dp(12),dp(9),dp(12),dp(9));background=shape(panel);minHeight=dp(46)}
    private fun add(parent:LinearLayout,view:View,margin:Int=8){parent.addView(view,LinearLayout.LayoutParams(-1,-2).apply{topMargin=dp(margin)})}
    private fun weighted(parent:LinearLayout,view:View,w:Float=1f,margin:Int=4){parent.addView(view,LinearLayout.LayoutParams(0,-2,w).apply{leftMargin=dp(margin);rightMargin=dp(margin)})}
    private fun heading(parent:LinearLayout,value:String){val r=row();weighted(r,text(value,24f,ink,true).apply{if(Build.VERSION.SDK_INT>=28)isAccessibilityHeading=true},4f,0);r.addView(button(getString(R.string.native_help_button),{help(value,when(current){"Nouveautés","Suppressions","Historique"->getString(R.string.native_help_history);"Mes demandes","Communauté","Demande","Nouvelle demande"->getString(R.string.native_help_requests);"Mon compte","Avatars"->getString(R.string.native_help_account);"Notifications"->getString(R.string.native_help_notifications);"Paramètres"->getString(R.string.native_help_settings);"Administration"->getString(R.string.native_help_admin);else->getString(R.string.native_help_general)})}),LinearLayout.LayoutParams(dp(82),dp(42)));add(parent,r,2)}
    private fun toast(value:String){Toast.makeText(this,value,Toast.LENGTH_SHORT).show()}
    private fun help(title:String,value:String){AlertDialog.Builder(this).setTitle(title).setMessage(value).setPositiveButton(getString(R.string.native_close),null).show()}
    private fun selectedSpinner(items:List<String>,selected:Int,action:(Int)->Unit)=Spinner(this).apply{
        adapter=ArrayAdapter(this@MainActivity,android.R.layout.simple_spinner_item,items).apply{setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)}
        background=shape(panel);setPadding(dp(5),0,dp(5),0);minimumHeight=dp(44);setSelection(selected.coerceIn(0,items.lastIndex));onItemSelectedListener=object:AdapterView.OnItemSelectedListener{override fun onNothingSelected(parent:AdapterView<*>?){};override fun onItemSelected(parent:AdapterView<*>?,view:View?,position:Int,id:Long){action(position)}}
    }
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        Net.uiLanguage=getString(R.string.native_language_code)
        if(!Instance.ready()){startActivity(Intent(this,SetupActivity::class.java));finish();return}
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE);window.statusBarColor=bg;window.navigationBarColor=bg
        prefs=getSharedPreferences("native-ui",MODE_PRIVATE);pageSize=prefs.getInt("page_size",40).takeIf{it in listOf(20,40,60,100,150)}?:40;gridMode=prefs.getBoolean("grid",true)
        cache=CatalogCache(this);posters=PosterStore(this);posters.limit(prefs.getInt("poster_limit",50).takeIf{it in listOf(10,25,50,100)}?:50)
        File(cacheDir,"update.apk").delete()
        val root=column().apply{setBackgroundColor(bg)}
        header=row().apply{setPadding(dp(8),dp(7),dp(8),dp(7));setBackgroundColor(panel)}
        nav=button("☰",{menu()}).apply{contentDescription=getString(R.string.native_open_menu);textSize=23f};header.addView(nav,LinearLayout.LayoutParams(dp(42),dp(46)))
        val brand=text(getString(R.string.native_brand),18f,mint,true).apply{maxLines=2;setPadding(dp(10),0,dp(4),0)};header.addView(brand,LinearLayout.LayoutParams(0,-2,1f))
        bell=button("🔔",{showNotices(1)}).apply{contentDescription=getString(R.string.native_notifications);textSize=18f};header.addView(bell,LinearLayout.LayoutParams(dp(44),dp(46)))
        val face=FrameLayout(this).apply{background=shape(Color.rgb(38,77,80),mint,24);clipToOutline=true;contentDescription=getString(R.string.native_account);isClickable=true;isFocusable=true;setOnClickListener{account()}}
        initials=text("?",15f,mint,true).apply{gravity=Gravity.CENTER};face.addView(initials,FrameLayout.LayoutParams(-1,-1))
        avatar=ImageView(this).apply{scaleType=ImageView.ScaleType.CENTER_CROP};face.addView(avatar,FrameLayout.LayoutParams(-1,-1));header.addView(face,LinearLayout.LayoutParams(dp(44),dp(44)).apply{leftMargin=dp(5)})
        root.addView(header)
        val stateRow=row().apply{setPadding(dp(12),dp(5),dp(10),dp(5))}
        status=text(getString(R.string.native_connecting,HOST),12f,mint).apply{accessibilityLiveRegion=View.ACCESSIBILITY_LIVE_REGION_POLITE};stateRow.addView(status,LinearLayout.LayoutParams(0,-2,1f));val sync=button("↻",{refresh(true)}).apply{contentDescription=getString(R.string.native_sync_catalogue);textSize=22f};stateRow.addView(sync,LinearLayout.LayoutParams(dp(40),dp(40)));root.addView(stateRow)
        val frame=FrameLayout(this);root.addView(frame,LinearLayout.LayoutParams(-1,0,1f))
        web=WebView(this);frame.addView(web,FrameLayout.LayoutParams(-1,-1));web.visibility=View.GONE
        web.settings.apply{userAgentString=userAgentString+" PLXAndroid/3.0-preview2";javaScriptEnabled=true;domStorageEnabled=false;allowFileAccess=false;allowContentAccess=false;javaScriptCanOpenWindowsAutomatically=false;setSupportMultipleWindows(false);mixedContentMode=WebSettings.MIXED_CONTENT_NEVER_ALLOW;cacheMode=WebSettings.LOAD_NO_CACHE;saveFormData=false;safeBrowsingEnabled=true}
        CookieManager.getInstance().setAcceptCookie(true);CookieManager.getInstance().setAcceptThirdPartyCookies(web,false)
        web.webViewClient=object:WebViewClient(){
            override fun shouldOverrideUrlLoading(view:WebView,req:WebResourceRequest):Boolean{
                if(trusted(req.url)){
                    if(req.isForMainFrame&&signedIn&&req.method=="GET"&&req.url.query==null){
                        when(req.url.path){"/"->{showHome();return true};"/catalogue/"->{showCatalogue();return true};"/nouveautes/"->{showHistory("new",1);return true};"/suppressions/"->{showHistory("removed",1);return true};"/historique/"->{showHistory("history",1);return true};"/demandes/"->{showRequests("mine",1);return true};"/demandes/communaute/"->{showRequests("community",1);return true};"/notifications/"->{showNotices(1);return true};"/compte/avatar/"->{showAvatars();return true}}
                    }
                    return false
                }
                if(req.isForMainFrame&&req.url.scheme=="https")AlertDialog.Builder(this@MainActivity).setMessage(getString(R.string.native_open_external)).setNegativeButton(getString(R.string.native_cancel),null).setPositiveButton(getString(R.string.native_open)){_,_->try{startActivity(Intent(Intent.ACTION_VIEW,req.url))}catch(_:Exception){}}.show()
                return true
            }
            override fun onPageStarted(view:WebView,url:String,favicon:android.graphics.Bitmap?){
                if(!trusted(Uri.parse(url))){view.stopLoading();view.visibility=View.GONE;invalidateLocal();status.text=getString(R.string.native_external_blocked);return}
                val path=Uri.parse(url).path.orEmpty()
                if(path in listOf("/login/","/verification/","/logout/")){if(signedIn||offline)invalidateLocal();authWeb=true;releaseChecked=false;updateHeader()}
            }
            override fun onPageFinished(view:WebView,url:String){
                CookieManager.getInstance().flush();val uri=Uri.parse(url);val path=uri.path.orEmpty()
                if(path=="/login/")view.clearHistory()
                if(trusted(uri)&&path !in listOf("/login/","/verification/","/verification/qr/","/logout/")){
                    if(authWeb||System.currentTimeMillis()-lastAttempt>60000)refresh(false)
                }
            }
        }
        web.webChromeClient=object:WebChromeClient(){
            override fun onShowFileChooser(view:WebView,callback:ValueCallback<Array<Uri>>,params:WebChromeClient.FileChooserParams):Boolean{
                chooser?.onReceiveValue(null);chooser=null
                if(!trusted(Uri.parse(view.url.orEmpty()))||!signedIn){callback.onReceiveValue(null);return true}
                chooser=callback;val apk=params.acceptTypes.any{it.contains("apk")||it.contains("android.package-archive")}
                val intent=Intent(Intent.ACTION_OPEN_DOCUMENT).apply{addCategory(Intent.CATEGORY_OPENABLE);type=if(apk)"*/*" else "image/*";putExtra(Intent.EXTRA_ALLOW_MULTIPLE,!apk&&params.mode==WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE)}
                try{startActivityForResult(intent,20)}catch(_:Exception){chooser?.onReceiveValue(null);chooser=null};return true
            }
        }
        native=column().apply{setPadding(dp(12),dp(4),dp(12),dp(4))};frame.addView(native,FrameLayout.LayoutParams(-1,-1))
        root.addView(text(getString(R.string.native_footer),10f,muted).apply{gravity=Gravity.END;setPadding(0,dp(4),0,dp(5))})
        setContentView(root);updateHeader();showCatalogue();scheduleNotices()
        if(Net.cookie().isBlank())openWeb("/login/",true) else refresh(false)
    }
    private fun updateHeader(force:Boolean=false){
        initials.text=username.take(2).uppercase().ifEmpty{"?"}
        val access=signedIn||offline;nav.isEnabled=access;bell.isEnabled=signedIn;bell.text=if(unreadCount>0)"🔔 $unreadCount" else "🔔";bell.contentDescription=getString(R.string.native_unread_desc,unreadCount)
        val path=profile?.optString("avatar").orEmpty();val k=if(signedIn)"${profile?.optLong("user_id")}:$path" else "";if(force||k!=displayedAvatarKey){displayedAvatarKey=k;avatar.setImageDrawable(null);avatar.tag=Any();if(signedIn&&path.isNotBlank())posters.load(avatar,path,null,true,Net.cookie(),false)}
    }
    private fun openWeb(path:String,login:Boolean=false){require(path.startsWith("/")&&!path.startsWith("//"));if(!login&&!signedIn){toast(getString(R.string.native_active_session));return};screenEpoch++;current="Web";authWeb=login;native.visibility=View.GONE;web.visibility=View.VISIBLE;val epoch=screenEpoch
        // Set only a display preference, on the configured HTTPS host, before navigation.
        CookieManager.getInstance().setCookie(HOST+"/","plx_android_language=${Net.uiLanguage}; Path=/; Secure; HttpOnly; SameSite=Lax"){ok->
            if(!isDestroyed&&epoch==screenEpoch){
                if(ok)CookieManager.getInstance().flush()
                web.loadUrl(HOST+path)
            }
        }
    }
    private fun screen(name:String):LinearLayout{screenEpoch++;current=name;web.visibility=View.GONE;native.visibility=View.VISIBLE;native.removeAllViews();return native}
    private fun scroll(parent:LinearLayout):LinearLayout{val s=ScrollView(this).apply{isFillViewport=false};parent.addView(s,LinearLayout.LayoutParams(-1,0,1f));val content=column();s.addView(content);return content}
    private fun requireOnline():Boolean{if(!signedIn){toast(getString(R.string.native_online_required));return false};return true}
    private fun menu(){
        if(!signedIn&&!offline){openWeb("/login/",true);return}
        val options=mutableListOf<Pair<String,()->Unit>>(getString(R.string.native_home) to {showHome()},getString(R.string.native_catalogue) to {showCatalogue()},getString(R.string.native_new) to {showHistory("new",1)},getString(R.string.native_removed) to {showHistory("removed",1)},getString(R.string.native_history) to {showHistory("history",1)},getString(R.string.native_my_requests) to {showRequests("mine",1)},getString(R.string.native_community) to {showRequests("community",1)},getString(R.string.native_notice_count,unreadCount) to {showNotices(1)},getString(R.string.native_account) to {account()},getString(R.string.native_settings) to {settings()},getString(R.string.native_check_updates) to {if(requireOnline())checkRelease(true)})
        if(isAdmin)options.add(getString(R.string.native_admin) to {admin()});options.add(getString(R.string.native_logout) to {confirmLogout()})
        AlertDialog.Builder(this).setTitle(getString(R.string.native_brand)).setItems(options.map{it.first}.toTypedArray()){_,i->options[i].second.invoke()}.show()
    }
    private fun showHome(){val root=screen("Accueil");val c=scroll(root);add(c,text(getString(R.string.native_library_heading),13f,mint,true));heading(c,getString(R.string.native_welcome));add(c,text(getString(R.string.native_intro)));add(c,button(getString(R.string.native_explore),{showCatalogue()},true));add(c,button(getString(R.string.native_new),{showHistory("new",1)}));add(c,button(getString(R.string.native_my_requests),{showRequests("mine",1)}));add(c,button(getString(R.string.native_community),{showRequests("community",1)}));add(c,text(getString(R.string.native_last_phone,displayDate(lastStamp)),13f,muted))}
    private fun showCatalogue(){
        val root=screen("Catalogue");val top=row();weighted(top,text(getString(R.string.native_catalogue),23f,ink,true).apply{if(Build.VERSION.SDK_INT>=28)isAccessibilityHeading=true},3f,0);top.addView(button(getString(R.string.native_help_button),{help(getString(R.string.native_catalogue),getString(R.string.native_catalogue_help))}),LinearLayout.LayoutParams(dp(82),dp(42)));root.addView(top)
        val search=field(getString(R.string.native_search),query);add(root,search,3)
        val controls=row();val cat=selectedSpinner(categories,keys.indexOf(categoryKey).coerceAtLeast(0)){i->if(keys[i]!=categoryKey){categoryKey=keys[i];pageNumber=1;renderPage()}};weighted(controls,cat,1.3f)
        val size=selectedSpinner(listOf("20 / page","40 / page","60 / page","100 / page","150 / page"),listOf(20,40,60,100,150).indexOf(pageSize)){i->val n=listOf(20,40,60,100,150)[i];if(n!=pageSize){pageSize=n;pageNumber=1;prefs.edit().putInt("page_size",n).apply();renderPage()}};weighted(controls,size,1f);add(root,controls,4)
        val modes=row();weighted(modes,button(getString(R.string.native_grid),{if(!gridMode){gridMode=true;prefs.edit().putBoolean("grid",true).apply();showCatalogue()}},gridMode));weighted(modes,button(getString(R.string.native_list),{if(gridMode){gridMode=false;prefs.edit().putBoolean("grid",false).apply();showCatalogue()}},!gridMode));add(root,modes,4)
        countLabel=text(getString(R.string.native_loading_catalogue),13f,muted);add(root,countLabel,5)
        grid=GridView(this).apply{numColumns=if(gridMode)if(resources.configuration.screenWidthDp>=600)4 else 2 else 1;horizontalSpacing=dp(8);verticalSpacing=dp(8);stretchMode=GridView.STRETCH_COLUMN_WIDTH;clipToPadding=false;setPadding(0,dp(5),0,dp(5));isVerticalScrollBarEnabled=true}
        root.addView(grid,LinearLayout.LayoutParams(-1,0,1f))
        val paging=row();prevPage=button(getString(R.string.native_previous),{if(pageNumber>1){pageNumber--;renderPage()}});nextPage=button(getString(R.string.native_next),{if(pageNumber<pageCount){pageNumber++;renderPage()}});weighted(paging,prevPage);weighted(paging,nextPage);add(root,paging,3)
        val request=Runnable{if(current=="Catalogue")renderPage()};search.addTextChangedListener(object:TextWatcher{override fun beforeTextChanged(s:CharSequence?,start:Int,count:Int,after:Int){};override fun onTextChanged(s:CharSequence?,start:Int,before:Int,count:Int){query=s.toString();pageNumber=1;ui.removeCallbacks(request);ui.postDelayed(request,180)};override fun afterTextChanged(s:Editable?){} })
        renderPage()
    }
    private fun renderPage(){
        if(current!="Catalogue"||!::grid.isInitialized)return
        val epoch=authEpoch;val s=screenEpoch;val p=++pageEpoch;val q=query;val cat=categoryKey;val num=pageNumber;val n=pageSize
        if(!signedIn&&!offline){grid.adapter=null;countLabel.text=getString(R.string.native_login_required);return}
        worker.execute{try{val result=cache.page(q,cat,num,n);runOnUiThread{if(isDestroyed||epoch!=authEpoch||s!=screenEpoch||p!=pageEpoch||current!="Catalogue")return@runOnUiThread;pageNumber=result.page;pageCount=result.pages;countLabel.text=getString(R.string.native_catalogue_page,result.total,result.page,result.pages)+(if(result.total>0)" · ${(result.page-1)*n+1}–${minOf(result.page*n,result.total)}" else "");prevPage.isEnabled=pageNumber>1;prevPage.alpha=if(prevPage.isEnabled)1f else .4f;nextPage.isEnabled=pageNumber<pageCount;nextPage.alpha=if(nextPage.isEnabled)1f else .4f;grid.adapter=CatalogAdapter(result.rows,gridMode);grid.setOnItemClickListener{_,_,i,_->result.rows.getOrNull(i)?.let{showDetail(it)}};grid.setSelection(0)}}catch(_:Exception){runOnUiThread{if(s==screenEpoch)countLabel.text=getString(R.string.native_cache_unavailable)}}}
    }
    private inner class CatalogAdapter(private val items:List<Title>,private val cards:Boolean):BaseAdapter(){
        override fun getCount()=items.size;override fun getItem(position:Int)=items[position];override fun getItemId(position:Int)=items[position].id
        override fun getView(position:Int,convertView:View?,parent:ViewGroup):View{
            val t=items[position];val card=(convertView as? LinearLayout)?:LinearLayout(this@MainActivity).apply{
                orientation=if(cards)LinearLayout.VERTICAL else LinearLayout.HORIZONTAL;gravity=Gravity.CENTER_VERTICAL;setPadding(dp(6),dp(6),dp(6),dp(6));background=shape(panel)
                val img=ImageView(this@MainActivity).apply{scaleType=ImageView.ScaleType.CENTER_CROP;setBackgroundColor(Color.rgb(35,51,65));contentDescription=getString(R.string.native_poster)}
                if(cards){val width=resources.configuration.screenWidthDp/(if(resources.configuration.screenWidthDp>=600)4 else 2)-25;addView(img,LinearLayout.LayoutParams(-1,dp((width*1.48).toInt().coerceIn(140,290))))}else addView(img,LinearLayout.LayoutParams(dp(54),dp(80)))
                val labels=column().apply{setPadding(dp(7),dp(5),dp(3),dp(3))};val kind=text("",11f,mint,true);labels.addView(kind);val title=text("",15f,ink,true).apply{maxLines=2;ellipsize=TextUtils.TruncateAt.END;minLines=if(cards)2 else 1};labels.addView(title);labels.addView(text("",13f,muted));if(cards)addView(labels,LinearLayout.LayoutParams(-1,-2))else addView(labels,LinearLayout.LayoutParams(0,-2,1f))
            }
            val img=card.getChildAt(0) as ImageView;val labels=card.getChildAt(1) as LinearLayout;(labels.getChildAt(0) as TextView).text=categories.getOrElse(keys.indexOf(t.category)){t.category};(labels.getChildAt(1) as TextView).text=t.title;(labels.getChildAt(2) as TextView).text=t.year
            posters.load(img,"/catalogue/${t.id}/affiche/",t.poster,signedIn,Net.cookie(),!isAdmin)
            return card
        }
    }
    private fun showDetail(t:Title){
        val root=screen("Fiche");val c=scroll(root);add(c,button(getString(R.string.native_back_catalogue),{showCatalogue()}));heading(c,t.title);add(c,text("${t.year} · ${categories.getOrElse(keys.indexOf(t.category)){t.category}}",14f,mint))
        val image=ImageView(this).apply{scaleType=ImageView.ScaleType.FIT_CENTER;setBackgroundColor(panel)};c.addView(image,LinearLayout.LayoutParams(-1,dp(230)));posters.load(image,"/catalogue/${t.id}/affiche/",t.poster,signedIn,Net.cookie(),!isAdmin)
        val info=text(if(signedIn)getString(R.string.native_loading_summary) else getString(R.string.native_summary_online));add(c,info)
        if(signedIn)fetch("detail/${t.id}/",{j->info.text=j.optString("summary").ifBlank{getString(R.string.native_no_summary)}+getString(R.string.native_genres_prefix)+arrayStrings(j.optJSONArray("genres")).joinToString(", ")+getString(R.string.native_actors_prefix)+arrayStrings(j.optJSONArray("actors")).joinToString(", ")},{info.text=getString(R.string.native_summary_unavailable)})
        if(t.kind=="show"){
            val s=screenEpoch;val e=authEpoch;worker.execute{try{val seasons=cache.children(t.plexKey);runOnUiThread{if(s==screenEpoch&&e==authEpoch&&!isDestroyed){add(c,text(getString(R.string.native_seasons),18f,mint,true));for(season in seasons)add(c,button(getString(R.string.native_season_number,season.optInt("season_number")),{showSeason(t,season)}))}}}catch(_:Exception){}}
        }
    }
    private fun showSeason(t:Title,season:JSONObject){val root=screen("Saison");val c=scroll(root);add(c,button("‹ ${t.title}",{showDetail(t)}));heading(c,getString(R.string.native_season_number,season.optInt("season_number")));val s=screenEpoch;val e=authEpoch;worker.execute{try{val episodes=cache.children(season.optString("plex_key"));runOnUiThread{if(s==screenEpoch&&e==authEpoch&&!isDestroyed)for(ep in episodes)add(c,text("${ep.optInt("episode_number")}. ${ep.optString("title")}",16f))}}catch(_:Exception){}}}
    private fun arrayStrings(a:JSONArray?):List<String> = if(a==null)emptyList() else (0 until a.length()).map{a.optString(it)}
    private fun items(j:JSONObject):List<JSONObject>{val a=j.optJSONArray("items")?:return emptyList();return (0 until a.length()).map{a.getJSONObject(it)}}
    private fun fetch(path:String,success:(JSONObject)->Unit,fail:(()->Unit)?=null,fields:Map<String,String>?=null){
        if(!requireOnline())return;val e=authEpoch;val s=screenEpoch;val cookie=Net.cookie();val csrf=profile?.optString("csrf").orEmpty()
        worker.execute{try{val j=if(fields==null)Net.json(API2+path,cookie)else Net.post(API2+path,cookie,csrf,fields);runOnUiThread{if(e==authEpoch&&s==screenEpoch&&!isDestroyed)success(j)}}catch(ex:Exception){runOnUiThread{if(e==authEpoch&&!isDestroyed){if(ex is HttpFailure&&ex.status in listOf(301,302,401,403,503)){refresh(true)};if(s==screenEpoch){if(fail!=null)fail()else toast(getString(R.string.native_action_failed))}}}}}
    }
    private fun pageControls(c:LinearLayout,j:JSONObject,action:(Int)->Unit){val p=j.optInt("page",1);val pages=j.optInt("pages",1);add(c,text(getString(R.string.native_result_page,j.optInt("total"),p,pages),13f,muted));val r=row();if(p>1)weighted(r,button(getString(R.string.native_previous),{action(p-1)}));if(p<pages)weighted(r,button(getString(R.string.native_next),{action(p+1)}));if(r.childCount>0)add(c,r)}
    private fun block(c:LinearLayout,title:String,detail:String,action:(()->Unit)?=null){val card=column().apply{background=shape(panel);setPadding(dp(12),dp(10),dp(12),dp(10))};add(card,text(title,16f,ink,true),0);if(detail.isNotBlank())add(card,text(detail,13f,muted),4);if(action!=null){card.isClickable=true;card.isFocusable=true;card.setOnClickListener{action()}};add(c,card,7)}
    private fun showHistory(mode:String,p:Int,period:String="7"){
        if(!requireOnline())return;val name=when(mode){"new"->"Nouveautés";"removed"->"Suppressions";else->"Historique"};val root=screen(name);heading(root,screenLabel(name));if(mode=="history")add(root,selectedSpinner(listOf(getString(R.string.native_last_7),getString(R.string.native_last_30),getString(R.string.native_all_history)),listOf("7","30","all").indexOf(period).coerceAtLeast(0)){i->val v=listOf("7","30","all")[i];if(v!=period)showHistory(mode,1,v)});val c=scroll(root);val loading=text(getString(R.string.native_loading),14f,muted);add(c,loading);fetch("history/?mode=$mode&period=$period&page=$p",{j->c.removeAllViews();pageControls(c,j){showHistory(mode,it,period)};for(x in items(j))block(c,x.optString("title"),listOf(x.optString("action"),x.optString("category"),x.optString("kind"),x.optString("subtitle").takeIf{it!=x.optString("title")}.orEmpty(),displayDate(x.optString("date"))).filter{it.isNotBlank()}.joinToString(" · "));if(items(j).isEmpty())add(c,text(getString(R.string.native_no_events)));pageControls(c,j){showHistory(mode,it,period)}},{loading.text=getString(R.string.native_history_failed)})
    }
    private fun showRequests(mode:String,p:Int){
        if(!requireOnline())return;val root=screen(if(mode=="mine")"Mes demandes" else "Communauté");heading(root,screenLabel(current));add(root,button(getString(R.string.native_new_request_button),{createRequest()},true));val c=scroll(root);val loading=text(getString(R.string.native_loading),14f,muted);add(c,loading);fetch("requests/?mode=$mode&page=$p",{j->c.removeAllViews();pageControls(c,j){showRequests(mode,it)};for(x in items(j))block(c,x.optString("title"),getString(R.string.native_request_row,x.optString("category"),x.optString("status"),x.optInt("votes"))){requestDetail(mode,x.getLong("id"))};if(items(j).isEmpty())add(c,text(getString(R.string.native_no_requests)));pageControls(c,j){showRequests(mode,it)}},{loading.text=getString(R.string.native_requests_failed)})
    }
    private fun requestDetail(mode:String,id:Long){
        if(!requireOnline())return;val root=screen("Demande");val c=scroll(root);add(c,button(getString(R.string.native_back_requests),{showRequests(mode,1)}));val loading=text(getString(R.string.native_loading));add(c,loading);fetch("requests/$id/?mode=$mode",{j->c.removeView(loading);heading(c,j.optString("title"));add(c,text(getString(R.string.native_request_detail_row,j.optString("category"),j.optString("kind"),j.optString("status"),j.optInt("votes"))));val comment=j.optString("private_comment");if(comment.isNotBlank())block(c,getString(R.string.native_private_details),comment);if(j.optBoolean("open")||j.optBoolean("interest")){val joined=j.optBoolean("interest");add(c,button(if(joined)getString(R.string.native_withdraw_interest) else getString(R.string.native_join_interest),{AlertDialog.Builder(this).setTitle(if(joined)getString(R.string.native_withdraw_confirm) else getString(R.string.native_join_confirm)).setPositiveButton(getString(R.string.native_confirm)){_,_->fetch("requests/$id/vote/",{if(joined)showRequests(mode,1)else requestDetail(mode,id)},fields=mapOf("action" to if(joined)"withdraw" else "join"))}.setNegativeButton(getString(R.string.native_cancel),null).show()},!joined))};val notes=j.optJSONArray("notes");if(notes!=null)for(i in 0 until notes.length()){val n=notes.getJSONObject(i);block(c,displayDate(n.optString("date")),n.optString("text"))}},{loading.text=getString(R.string.native_request_failed)})
    }
    private fun createRequest(){
        if(!requireOnline())return;val root=screen("Nouvelle demande");val c=scroll(root);heading(c,getString(R.string.native_new_request));add(c,text(getString(R.string.native_request_intro),14f,muted));val cat=selectedSpinner(categories.drop(1),0){};add(c,cat);val kind=selectedSpinner(listOf(getString(R.string.native_kind_movie),getString(R.string.native_kind_show),getString(R.string.native_kind_season),getString(R.string.native_kind_episode)),0){};add(c,kind)
        val fields=linkedMapOf("title" to field(getString(R.string.native_field_title)),"original_title" to field(getString(R.string.native_field_original)),"year" to field(getString(R.string.native_field_year)),"season_number" to field(getString(R.string.native_field_season)),"episode_number" to field(getString(R.string.native_field_episode)),"private_comment" to field(getString(R.string.native_private_details)),"reference_url" to field(getString(R.string.native_field_url)));fields.values.forEach{add(c,it)};val msg=text("",14f,mint);add(c,msg)
        var sending=false;val submit=button(getString(R.string.native_review_request),{
            if(!sending){sending=true;val data=fields.mapValues{it.value.text.toString()}.toMutableMap();data["category"]=keys[cat.selectedItemPosition+1];data["kind"]=listOf("movie","show","season","episode")[kind.selectedItemPosition];data["action"]="review";msg.text=getString(R.string.native_reviewing);fetch("requests/create/",{j->sending=false;val errors=j.optJSONObject("errors");if(errors!=null){msg.text=errors.keys().asSequence().joinToString("\n"){k->"$k : ${arrayStrings(errors.optJSONArray(k)).joinToString(" ")}"}}else{val details=(arrayStrings(j.optJSONArray("hits"))+arrayStrings(j.optJSONArray("duplicates"))).distinct().joinToString("\n");if(j.optBoolean("blocked")){msg.text=getString(R.string.native_duplicate_blocked,details)}else{msg.text=getString(R.string.native_review_ok);AlertDialog.Builder(this).setTitle(getString(R.string.native_confirm_request)).setMessage(data["title"]+if(details.isNotBlank())getString(R.string.native_possible_matches,details) else "").setNegativeButton(getString(R.string.native_cancel),null).setPositiveButton(getString(R.string.native_send)){_,_->if(!sending){sending=true;data["action"]="create";data["review"]=j.getString("review");fetch("requests/create/",{r->sending=false;if(r.optBoolean("created")){toast(getString(R.string.native_request_sent));showRequests("mine",1)}else msg.text=getString(R.string.native_request_changed)},{sending=false;msg.text=getString(R.string.native_send_failed)},data)}}.show()}}},{sending=false;msg.text=getString(R.string.native_review_failed)},data)}
        },true);add(c,submit)
    }
    private fun showNotices(p:Int){
        if(!requireOnline())return;val root=screen("Notifications");heading(root,getString(R.string.native_notifications));add(root,button(getString(R.string.native_mark_read),{fetch("notices/read/",{showNotices(1);refresh(false)},fields=mapOf("all" to "1"))}));val c=scroll(root);val loading=text(getString(R.string.native_loading));add(c,loading);fetch("notices/?page=$p",{j->c.removeAllViews();pageControls(c,j){showNotices(it)};for(x in items(j)){val read=x.optBoolean("read");block(c,(if(read)"" else "● ")+x.optString("text"),displayDate(x.optString("date")),if(read)null else ({fetch("notices/read/",{showNotices(p);refresh(false)},fields=mapOf("id" to x.getLong("id").toString()))}))};if(items(j).isEmpty())add(c,text(getString(R.string.native_no_notifications)));pageControls(c,j){showNotices(it)}},{loading.text=getString(R.string.native_notifications_failed)})
    }
    private fun account(){
        if(!signedIn&&!offline){openWeb("/login/",true);return};val root=screen("Mon compte");val c=scroll(root);heading(c,getString(R.string.native_account));block(c,username,if(isAdmin)getString(R.string.native_administrator) else getString(R.string.native_member));add(c,text(getString(R.string.native_last_sync,displayDate(lastStamp)),14f,muted));add(c,button(getString(R.string.native_choose_avatar),{showAvatars()}));add(c,button(getString(R.string.native_upload_avatar),{chooseImage()}));add(c,button(getString(R.string.native_change_password),{openWeb("/compte/")}));add(c,button(getString(R.string.native_settings),{settings()}));add(c,button(getString(R.string.native_logout),{confirmLogout()}))
    }
    private fun showAvatars(){
        if(!requireOnline())return;val root=screen("Avatars");heading(root,getString(R.string.native_choose_avatar));add(root,button(getString(R.string.native_initials),{fetch("avatars/choose/",{if(it.optBoolean("ok")){refresh(true);account()}},fields=mapOf("action" to "reset"))}));add(root,button(getString(R.string.native_personal_image),{chooseImage()}));val g=GridView(this).apply{numColumns=3;horizontalSpacing=dp(8);verticalSpacing=dp(8)};root.addView(g,LinearLayout.LayoutParams(-1,0,1f));fetch("avatars/",{j->val rows=items(j);g.adapter=object:BaseAdapter(){override fun getCount()=rows.size;override fun getItem(p:Int)=rows[p];override fun getItemId(p:Int)=rows[p].getLong("id");override fun getView(p:Int,v:View?,parent:ViewGroup):View{val x=rows[p];val card=column().apply{background=shape(panel);setPadding(dp(6),dp(6),dp(6),dp(6))};val img=ImageView(this@MainActivity).apply{scaleType=ImageView.ScaleType.FIT_CENTER};card.addView(img,LinearLayout.LayoutParams(-1,dp(90)));card.addView(text(x.optString("name"),12f,ink,true));posters.load(img,"/avatars/bibliotheque/${x.getLong("id")}/",null,true,Net.cookie(),false);return card}};g.setOnItemClickListener{_,_,p,_->val x=rows[p];AlertDialog.Builder(this).setTitle(getString(R.string.native_choose_named,x.optString("name"))).setPositiveButton(getString(R.string.native_choose)){_,_->fetch("avatars/choose/",{r->if(r.optBoolean("ok")){refresh(true);account()}else toast(getString(R.string.native_avatar_failed))},fields=mapOf("action" to "library","avatar" to x.getLong("id").toString()))}.setNegativeButton(getString(R.string.native_cancel),null).show()}})
    }
    private fun chooseImage(){if(!requireOnline())return;try{startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply{addCategory(Intent.CATEGORY_OPENABLE);type="image/*"},21)}catch(_:Exception){toast(getString(R.string.native_image_picker_failed))}}
    private fun importImage(uri:Uri){if(!requireOnline()||uri.scheme!="content")return;val epoch=authEpoch;val s=screenEpoch;val cookie=Net.cookie();val csrf=profile?.optString("csrf").orEmpty();worker.execute{try{val data=contentResolver.openInputStream(uri)?.use{input->val out=java.io.ByteArrayOutputStream();val b=ByteArray(8192);var n=0;while(true){val k=input.read(b);if(k<0)break;n+=k;check(n<=2*1024*1024);out.write(b,0,k)};out.toByteArray()}?:error("Image indisponible");val j=Net.uploadAvatar(data,cookie,csrf);runOnUiThread{if(epoch==authEpoch&&!isDestroyed&&s==screenEpoch){if(j.optBoolean("ok")){toast(getString(R.string.native_avatar_saved));refresh(true);account()}else toast(getString(R.string.native_image_rejected))}}}catch(_:Exception){runOnUiThread{if(epoch==authEpoch&&!isDestroyed)toast(getString(R.string.native_upload_failed))}}}}
    private fun admin(){if(!requireOnline()||!isAdmin)return;val root=screen("Administration");val c=scroll(root);heading(c,getString(R.string.native_admin));add(c,text(getString(R.string.native_admin_intro),14f,muted));for((label,path) in listOf(getString(R.string.native_admin_instance) to "/administration/instance/",getString(R.string.native_admin_users) to "/administration/",getString(R.string.native_admin_catalogue) to "/administration/catalogue/",getString(R.string.native_admin_conflicts) to "/administration/catalogue/anomalies/",getString(R.string.native_admin_requests) to "/administration/demandes/",getString(R.string.native_admin_avatars) to "/administration/avatars/",getString(R.string.native_admin_releases) to "/administration/android/"))add(c,button(label,{openWeb(path)}))}
    private fun settings(){val root=screen("Paramètres");val c=scroll(root);heading(c,getString(R.string.native_settings));add(c,text(getString(R.string.native_server,HOST),14f,muted));add(c,text(getString(R.string.native_change_server),13f,muted));add(c,text(getString(R.string.native_poster_cache),16f,ink,true));val sizes=listOf(10,25,50,100);add(c,selectedSpinner(sizes.map{getString(R.string.native_size_mb,it)},sizes.indexOf(prefs.getInt("poster_limit",50)).coerceAtLeast(0)){i->prefs.edit().putInt("poster_limit",sizes[i]).apply();posters.limit(sizes[i])});add(c,button(getString(R.string.native_clear_cache),{posters.clear();profile?.let{posters.setOwner(it.getLong("user_id").toString())};toast(getString(R.string.native_cache_cleared))}));add(c,button(getString(R.string.native_enable_alerts),{enableNotices()}));add(c,text(getString(R.string.native_periodic_alerts),13f,muted));add(c,button(getString(R.string.native_check_updates),{if(requireOnline())checkRelease(true)}));add(c,text(getString(R.string.native_offline_policy),13f,muted))}
    private fun invalidateLocal(){authEpoch++;signedIn=false;offline=false;isAdmin=false;username="";profile=null;unreadCount=0;lastStamp=null;releaseChecked=false;posters.clear();status.text=getString(R.string.native_plx_login_required);updateHeader(true);if(current=="Catalogue"&&::grid.isInitialized){grid.adapter=null;countLabel.text=getString(R.string.native_login_required)};worker.execute{try{cache.wipe();posters.clear()}catch(_:Exception){}}}
    private fun confirmLogout(){AlertDialog.Builder(this).setTitle(getString(R.string.native_logout)).setMessage(getString(R.string.native_logout_warning)).setNegativeButton(getString(R.string.native_cancel),null).setPositiveButton(getString(R.string.native_logout)){_,_->logoutLocal()}.show()}
    private fun logoutLocal(){val cookie=Net.cookie();val csrf=profile?.optString("csrf").orEmpty();invalidateLocal();getSharedPreferences("notices",MODE_PRIVATE).edit().clear().apply();worker.execute{try{if(cookie.isNotBlank()&&csrf.isNotBlank())Net.post(API2+"logout/",cookie,csrf,emptyMap())}catch(_:Exception){};runOnUiThread{if(!isDestroyed)CookieManager.getInstance().removeAllCookies{CookieManager.getInstance().flush();web.clearHistory();web.clearCache(true);openWeb("/login/",true)}}}}
    private fun refresh(explicit:Boolean){
        if(busy){if(explicit||authWeb)refreshQueued=true;return};busy=true;lastAttempt=System.currentTimeMillis();val epoch=authEpoch;val cookie=Net.cookie();status.text=getString(R.string.native_refreshing)
        worker.execute{
            var verifiedAdmin=false
            try{
                if(cookie.isBlank())throw HttpFailure(401)
                val p=Net.json(API2+"profile/",cookie);check(p.getInt("api")==2);verifiedAdmin=p.getBoolean("admin")
                val owner=p.getLong("user_id").toString();if(cache.meta("owner")!=null&&cache.meta("owner")!=owner)cache.wipe()
                posters.setOwner(owner);if(p.getBoolean("admin")){posters.clear();posters.setOwner(owner)}
                val n=try{cache.sync(cookie,p)}catch(e:HttpFailure){if(e.status==409)cache.sync(cookie,p,true)else throw e}
                val stamp=cache.meta("last_sync")
                runOnUiThread{if(!isDestroyed&&epoch==authEpoch){val wasOnline=signedIn;val changedOwner=profile!=null&&profile?.optLong("user_id")!=p.optLong("user_id");signedIn=true;offline=false;isAdmin=p.getBoolean("admin");profile=p;username=p.optString("username");unreadCount=p.optInt("unread");lastStamp=stamp;updateHeader(explicit||!wasOnline);status.text=getString(R.string.native_synced,n,displayDate(stamp));if(authWeb||changedOwner){authWeb=false;showCatalogue()}else if(current=="Catalogue"&&(n>0||!wasOnline||explicit))renderPage();if(!prefs.getBoolean("asked_notices",false)){prefs.edit().putBoolean("asked_notices",true).apply();if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS),40)};if(!releaseChecked){releaseChecked=true;checkRelease(false)}}}
            }catch(e:Exception){
                val denied=e is HttpFailure&&(e.status in 300..399||e.status in listOf(401,403,503))
                val versionMissing=e is HttpFailure&&e.status==404
                if(denied||versionMissing||verifiedAdmin){try{cache.wipe()}catch(_:Exception){};posters.clear()}
                val allowed=!denied&&!versionMissing&&!verifiedAdmin&&try{cache.offlineAllowed(Net.cookie())}catch(_:Exception){false}
                val owner=if(allowed)cache.meta("owner").orEmpty() else "";val user=if(allowed)cache.meta("username").orEmpty() else "";val stamp=if(allowed)cache.meta("last_sync")else null
                if(allowed)posters.setOwner(owner)
                runOnUiThread{if(!isDestroyed&&epoch==authEpoch){signedIn=false;offline=allowed;isAdmin=false;profile=null;username=user;unreadCount=0;lastStamp=stamp;updateHeader();status.text=when{versionMissing->getString(R.string.native_compatible_server);allowed->getString(R.string.native_offline_status,displayDate(stamp));denied->getString(R.string.native_plx_login_required);else->getString(R.string.native_sync_failed)};if(allowed){if(current!="Catalogue")showCatalogue()else renderPage()}else if(denied){if(!(current=="Web"&&Uri.parse(web.url.orEmpty()).path in listOf("/login/","/verification/","/compte/")))openWeb("/login/",true)}else if(current=="Catalogue")renderPage() else if(current!="Web")showCatalogue()}}
            }finally{runOnUiThread{busy=false;if(refreshQueued&&!isDestroyed){refreshQueued=false;refresh(false)}}}
        }
    }
    private fun enableNotices(){if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS),40);scheduleNotices();toast(getString(R.string.native_periodic_check))}
    private fun scheduleNotices(){val info=JobInfo.Builder(71,ComponentName(this,NoticeJob::class.java)).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPeriodic(15*60*1000L).build();(getSystemService(JOB_SCHEDULER_SERVICE) as JobScheduler).let{if(it.getPendingJob(71)==null)it.schedule(info)}}
    private fun checkRelease(explicit:Boolean){if(updateBusy)return;updateBusy=true;val cookie=Net.cookie();val epoch=authEpoch
        worker.execute{try{val r=Net.json(API+"release/",cookie);val m=r.optJSONObject("release");runOnUiThread{if(!isDestroyed&&epoch==authEpoch){if(m!=null&&m.getLong("version_code")>Updater.installedCode(this)){AlertDialog.Builder(this).setTitle("PLX ${m.getString("version")}").setMessage(m.optString("notes")+getString(R.string.native_download_size,m.getLong("size")/1024)).setNegativeButton(getString(R.string.native_later),null).setPositiveButton(getString(R.string.native_download)){_,_->downloadRelease(m,cookie,epoch)}.show()}else if(explicit)Toast.makeText(this,getString(R.string.native_no_update),Toast.LENGTH_SHORT).show()}}}catch(_:Exception){if(explicit)runOnUiThread{Toast.makeText(this,getString(R.string.native_review_failed),Toast.LENGTH_SHORT).show()}}finally{runOnUiThread{updateBusy=false}}}
    }
    private fun downloadRelease(m:JSONObject,cookie:String,epoch:Int){if(updateBusy)return;updateBusy=true;worker.execute{try{val file=Updater.download(this,m,cookie);runOnUiThread{if(!isDestroyed&&epoch==authEpoch){if(!packageManager.canRequestPackageInstalls()){AlertDialog.Builder(this).setMessage(getString(R.string.native_allow_install)).setPositiveButton(getString(R.string.native_settings)){_,_->startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:$packageName")))}.setNegativeButton(getString(R.string.native_cancel),null).show();file.delete()}else{try{Updater.install(this)}catch(_:Exception){Toast.makeText(this,getString(R.string.native_installer_failed),Toast.LENGTH_LONG).show()}}}else file.delete()}}catch(_:Exception){runOnUiThread{Toast.makeText(this,getString(R.string.native_apk_failed),Toast.LENGTH_LONG).show()}}finally{runOnUiThread{updateBusy=false}}}}
    @Deprecated("Legacy result used for broad Android compatibility")
    override fun onActivityResult(requestCode:Int,resultCode:Int,data:Intent?){super.onActivityResult(requestCode,resultCode,data);if(requestCode==21&&resultCode==RESULT_OK){data?.data?.let{importImage(it)};return};if(requestCode==20){val result=if(resultCode==RESULT_OK){val clip=data?.clipData;if(clip!=null)(0 until minOf(clip.itemCount,6)).map{clip.getItemAt(it).uri}.filterNotNull().filter{it.scheme=="content"}.toTypedArray() else data?.data?.takeIf{it.scheme=="content"}?.let{arrayOf(it)}}else null;chooser?.onReceiveValue(result);chooser=null}}
    @Deprecated("Back navigation compatible with Android 8")
    override fun onBackPressed(){if(current=="Web"&&web.canGoBack()&&!authWeb)web.goBack() else if((signedIn||offline)&&current!="Catalogue")showCatalogue()else super.onBackPressed()}
    override fun onResume(){super.onResume();ui.removeCallbacks(foregroundTick);ui.postDelayed(foregroundTick,60_000);if(Instance.ready()&&::web.isInitialized&&System.currentTimeMillis()-lastAttempt>60000&&Net.cookie().isNotBlank())refresh(false)}
    override fun onPause(){ui.removeCallbacks(foregroundTick);super.onPause()}
    override fun onDestroy(){chooser?.onReceiveValue(null);ui.removeCallbacksAndMessages(null);worker.shutdown();if(::posters.isInitialized)posters.close();if(::web.isInitialized){web.stopLoading();web.destroy()};super.onDestroy()}
}
