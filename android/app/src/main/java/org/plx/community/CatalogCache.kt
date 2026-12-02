package org.plx.community

import android.content.Context
import android.content.ContentValues
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import org.json.JSONObject

internal data class Title(val id:Long,val title:String,val year:String,val category:String,val kind:String,val poster:String,val plexKey:String)
internal data class CatalogPage(val rows:List<Title>,val total:Int,val page:Int,val pages:Int)
internal class CatalogCache(context:Context):SQLiteOpenHelper(context.applicationContext,"catalogue.db",null,2) {
    override fun onCreate(db:SQLiteDatabase){db.execSQL("CREATE TABLE item(id INTEGER PRIMARY KEY,title TEXT NOT NULL,kind TEXT NOT NULL,category TEXT NOT NULL,year TEXT,body TEXT NOT NULL,search TEXT NOT NULL,parent TEXT NOT NULL)");db.execSQL("CREATE INDEX item_kind_category ON item(kind,category,title COLLATE NOCASE)");db.execSQL("CREATE INDEX item_parent ON item(parent)");db.execSQL("CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL)")}
    override fun onUpgrade(db:SQLiteDatabase,oldVersion:Int,newVersion:Int){ db.execSQL("DROP TABLE IF EXISTS item");db.execSQL("DROP TABLE IF EXISTS meta");onCreate(db) }
    fun meta(k:String, db:SQLiteDatabase=readableDatabase):String?=db.rawQuery("SELECT v FROM meta WHERE k=?",arrayOf(k)).use{if(it.moveToFirst())it.getString(0)else null}
    private fun put(db:SQLiteDatabase,k:String,v:String){check(db.insertWithOnConflict("meta",null,ContentValues().apply{this.put("k",k);this.put("v",v)},SQLiteDatabase.CONFLICT_REPLACE)!=-1L)}
    private fun item(db:SQLiteDatabase,j:JSONObject){check(db.insertWithOnConflict("item",null,ContentValues().apply{this.put("id",j.getLong("id"));this.put("title",j.getString("title"));this.put("kind",j.getString("kind"));this.put("category",j.getString("category"));this.put("year",if(j.isNull("year"))"" else j.getString("year"));this.put("body",j.toString());this.put("search",searchKey(j.getString("title")));this.put("parent",j.optString("parent_key"))},SQLiteDatabase.CONFLICT_REPLACE)!=-1L)}
    fun wipe(){val db=writableDatabase;db.beginTransaction();try{db.delete("item",null,null);db.delete("meta",null,null);db.setTransactionSuccessful()}finally{db.endTransaction()}}
    fun offlineAllowed(cookie:String):Boolean=offlineLeaseAllowed(meta("offline")=="1",meta("verified")?.toLongOrNull(),meta("session_fingerprint"),cookie,System.currentTimeMillis())
    fun page(query:String,category:String,page:Int,size:Int):CatalogPage {
        require(size in listOf(20,40,60,100,150))
        val db=readableDatabase
        val args=mutableListOf<String>();var where="kind IN ('movie','show')"
        if(category.isNotEmpty()){where+=" AND category=?";args.add(category)}
        val q=searchKey(query.trim());if(q.isNotEmpty()){where+=" AND instr(search,?)>0";args.add(q)}
        val total=db.rawQuery("SELECT count(*) FROM item WHERE $where",args.toTypedArray()).use{it.moveToFirst();it.getInt(0)}
        val pages=maxOf(1,(total+size-1)/size);val current=page.coerceIn(1,pages)
        val rows=mutableListOf<Title>()
        db.rawQuery("SELECT id,title,year,category,kind,body FROM item WHERE $where ORDER BY title COLLATE NOCASE,id LIMIT ? OFFSET ?",(args+listOf(size.toString(),((current-1)*size).toString())).toTypedArray()).use{while(it.moveToNext()){
            val j=JSONObject(it.getString(5));rows.add(Title(it.getLong(0),it.getString(1),it.getString(2),it.getString(3),it.getString(4),j.optString("poster"),j.optString("plex_key")))
        }}
        return CatalogPage(rows,total,current,pages)
    }
    fun children(parent:String):List<JSONObject>{val out=mutableListOf<JSONObject>();readableDatabase.rawQuery("SELECT body FROM item WHERE parent=? AND kind IN ('season','episode')",arrayOf(parent)).use{while(it.moveToNext()){val j=JSONObject(it.getString(0));if(j.optString("parent_key")==parent)out.add(j)}};return out.sortedBy{if(it.optString("kind")=="season")it.optInt("season_number")else it.optInt("episode_number")}}
    fun sync(cookie:String, profile:JSONObject, force:Boolean=false):Int {
        val db=writableDatabase;db.beginTransaction()
        try{
            val owner=profile.getLong("user_id").toString();val gen=meta("generation",db);val old=meta("cursor",db);var count=0;var stamp=""
            if(force||meta("owner",db)!=owner||gen==null||old==null){
                db.delete("item",null,null);db.delete("meta",null,null)
                var after=0L;var head=0L;var generation="";var pages=0
                do{check(++pages<=500);val j=Net.json(API+"session/sync/?"+(if(after==0L)"mode=snapshot" else "mode=snapshot&after=$after&head=$head&generation=$generation"),cookie)
                    check(j.getInt("api")==1)
                    if(after==0L){head=j.getLong("head");generation=j.getString("generation");check(generation.matches(Regex("[0-9a-f-]{36}")))}
                    val a=j.getJSONArray("items");for(i in 0 until a.length()){item(db,a.getJSONObject(i));count++}
                    val next=j.getLong("next");if(j.getBoolean("more"))check(next>after);after=next;stamp=j.getString("server_time");if(!j.getBoolean("more"))break
                }while(true)
                put(db,"generation",generation);put(db,"cursor",head.toString());put(db,"owner",owner)
            }else{
                var cursor=old.toLong();var pages=0
                do{check(++pages<=500);val j=Net.json(API+"session/sync/?mode=delta&cursor=$cursor&generation=$gen",cookie);check(j.getInt("api")==1)
                    val a=j.getJSONArray("changes");for(i in 0 until a.length()){val c=a.getJSONObject(i);if(c.isNull("item"))db.delete("item","id=?",arrayOf(c.getLong("id").toString()))else item(db,c.getJSONObject("item"));count++}
                    val next=j.getLong("next");if(j.getBoolean("more"))check(next>cursor);cursor=next;stamp=j.getString("server_time");if(!j.getBoolean("more"))break
                }while(true);put(db,"cursor",cursor.toString())
            }
            put(db,"username",profile.optString("username"));put(db,"last_sync",stamp);put(db,"verified",System.currentTimeMillis().toString());put(db,"offline",if(profile.getBoolean("admin"))"0" else "1");put(db,"session_fingerprint",sessionFingerprint(cookie).orEmpty());db.setTransactionSuccessful();return count
        }finally{db.endTransaction()}
    }
}
