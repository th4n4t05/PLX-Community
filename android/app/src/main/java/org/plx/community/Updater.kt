package org.plx.community

import android.app.Activity
import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.database.Cursor
import android.database.MatrixCursor
import android.net.Uri
import android.os.Build
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import java.io.File
import java.io.FileNotFoundException
import java.security.MessageDigest
import org.json.JSONObject

internal object Updater{
    private fun code(p:PackageInfo):Long=if(Build.VERSION.SDK_INT>=28)p.longVersionCode else p.versionCode.toLong()
    fun installedCode(c:Context)=code(c.packageManager.getPackageInfo(c.packageName,0))
    private fun signatureSet(p:PackageInfo):Set<String>{
        val signatures=if(Build.VERSION.SDK_INT>=28)p.signingInfo?.apkContentsSigners else p.signatures
        return signatures?.map{sha(it.toByteArray())}?.toSet().orEmpty()
    }
    private fun sha(b:ByteArray)=MessageDigest.getInstance("SHA-256").digest(b).joinToString(""){"%02x".format(it.toInt() and 255)}
    fun download(c:Context,m:JSONObject,cookie:String):File{
        val expected=m.getString("sha256");val size=m.getLong("size");val version=m.getLong("version_code")
        require(expected.matches(Regex("[a-f0-9]{64}"))&&size in 1L..(30L*1024*1024)&&version>installedCode(c))
        val file=File(c.cacheDir,"update.apk");file.delete()
        try{
            val received=file.outputStream().use{Net.apk(API+"release/apk/?sha256=$expected",cookie,it,size)};check(received==size)
            val md=MessageDigest.getInstance("SHA-256");file.inputStream().use{val b=ByteArray(8192);while(true){val n=it.read(b);if(n<0)break;md.update(b,0,n)}}
            check(md.digest().joinToString(""){"%02x".format(it.toInt() and 255)}==expected)
            val pm=c.packageManager;val flags=if(Build.VERSION.SDK_INT>=28)PackageManager.GET_SIGNING_CERTIFICATES else PackageManager.GET_SIGNATURES
            val installed=pm.getPackageInfo(c.packageName,flags);val candidate=pm.getPackageArchiveInfo(file.absolutePath,flags)?:error("APK invalide")
            val cert=signatureSet(installed);check(cert.isNotEmpty()&&cert==signatureSet(candidate)&&candidate.packageName==c.packageName&&code(candidate)==version)
            return file
        }catch(e:Exception){file.delete();throw e}
    }
    fun install(a:Activity){val u=Uri.parse("content://${a.packageName}.update/update.apk");a.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(u,"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))}
}
class UpdateProvider:ContentProvider(){
    override fun onCreate()=true
    private fun file(uri:Uri):File{if(uri.path!="/update.apk")throw FileNotFoundException();val c=context?:throw FileNotFoundException();return File(c.cacheDir,"update.apk")}
    override fun getType(uri:Uri)="application/vnd.android.package-archive"
    override fun openFile(uri:Uri,mode:String):ParcelFileDescriptor{if(mode!="r")throw FileNotFoundException();return ParcelFileDescriptor.open(file(uri),ParcelFileDescriptor.MODE_READ_ONLY)}
    override fun query(uri:Uri,projection:Array<out String>?,selection:String?,selectionArgs:Array<out String>?,sortOrder:String?):Cursor{val f=file(uri);val cols=projection?.toList()?:listOf(OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE);return MatrixCursor(cols.toTypedArray()).apply{addRow(cols.map{when(it){OpenableColumns.DISPLAY_NAME->"PLX.apk";OpenableColumns.SIZE->f.length();else->null}})}}
    override fun insert(uri:Uri,values:ContentValues?):Uri?=throw UnsupportedOperationException()
    override fun update(uri:Uri,values:ContentValues?,selection:String?,selectionArgs:Array<out String>?):Int=throw UnsupportedOperationException()
    override fun delete(uri:Uri,selection:String?,selectionArgs:Array<out String>?):Int=throw UnsupportedOperationException()
}
