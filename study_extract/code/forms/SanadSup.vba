Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database
Private Function CONFR() As Boolean
'On Error Resume Next
'If IsNull(Me.sandy) Then
'MsgBox "يجب ادخال نوع السند ", vbCritical, "حقل مطلوب"
'Me.sandy.SetFocus
'CONFR = False
'Exit Function
'End If
'If IsNull(Me.txtcus) Then
'MsgBox "يجب ادخال اسم المورد ", vbCritical, "حقل مطلوب"
'Me.txtcus.SetFocus
'CONFR = False
'Exit Function
'End If
'If IsNull(Me.sanad_date) Then
'MsgBox "يجب ادخال تاريخ السند ", vbCritical, "حقل مطلوب"
'CONFR = False
'Exit Function
'End If
'If IsNull(Me.amount) Then
'MsgBox "يجب ادخال المبلغ ", vbCritical, "حقل مطلوب"
'Me.amount.SetFocus
'CONFR = False
'Exit Function
'End If
'If IsNull(Me.type) Then
'MsgBox "يجب ادخال نوع الدفع", vbCritical, "حقل مطلوب"
'Me.type.SetFocus
'CONFR = False
'Exit Function
'
'
'
'
'
'Else
'CONFR = True
'End If




End Function

Private Sub aedit_Click()
On Error Resume Next

Me.btnsavecat.Enabled = True
Me.anew.Enabled = False
Me.btnundocat.Enabled = True
Me.aedit.Enabled = False
Me.aeditsave.Enabled = True
Me.txtid.Enabled = True
Me.txtid.Locked = False

Me.type.Enabled = True
Me.type.Locked = False


Me.txtsanadid.Enabled = True
Me.txtsanadid.Locked = False
Me.txtdate.Enabled = True
Me.txtdate.Locked = False
Me.sandy.Enabled = True
Me.sandy.Locked = False
Me.txtcus.Enabled = True
Me.txtcus.Locked = False
Me.amount.Enabled = True
Me.amount.Locked = False
Me.data.Enabled = True
Me.data.Locked = False
Me.TTSHOP.Enabled = True
Me.TTSHOP.Locked = False
End Sub

Private Sub aeditsave_Click()
On Error Resume Next
    Me.btnsavecat.Enabled = False
Me.anew.Enabled = True
Me.btnundocat.Enabled = False
Me.aedit.Enabled = True
Me.aeditsave.Enabled = False
Me.txtid.Enabled = False
Me.txtid.Locked = True
Me.txtsanadid.Enabled = False
Me.txtsanadid.Locked = True
Me.txtdate.Enabled = False
Me.txtdate.Locked = True
Me.sandy.Enabled = False
Me.sandy.Locked = True
Me.txtcus.Enabled = False
Me.txtcus.Locked = True
Me.amount.Enabled = False
Me.amount.Locked = True
Me.type.Enabled = False
Me.type.Locked = True
Me.data.Enabled = False

Me.type.Enabled = False
Me.type.Locked = True

Me.data.Locked = True
Me.TTSHOP.Enabled = False
Me.TTSHOP.Locked = True
DoCmd.GoToRecord , , acNewRec
Me.txtcus.Requery

End Sub

Private Sub anew_Click()
On Error Resume Next
Me.btnsavecat.Enabled = True
Me.anew.Enabled = False
Me.btnundocat.Enabled = True
Me.aedit.Enabled = False
Me.aeditsave.Enabled = False
Me.txtid.Enabled = True
Me.txtid.Locked = False

Me.type.Enabled = True
Me.type.Locked = False



Me.txtsanadid.Enabled = True
Me.txtsanadid.Locked = False
Me.txtdate.Enabled = True
Me.txtdate.Locked = False
Me.sandy.Enabled = True
Me.sandy.Locked = False
Me.txtcus.Enabled = True
Me.txtcus.Locked = False
Me.amount.Enabled = True
Me.amount.Locked = False
Me.data.Enabled = True
Me.data.Locked = False
Me.TTSHOP.Enabled = True
Me.TTSHOP.Locked = False
DoCmd.GoToRecord , , acNewRec
Me.balance = 0
End Sub

Private Sub btnexit_Click()
On Error Resume Next
If MsgBox("هل تريد الخروج?", vbYesNo, "تأكيد الخروج") = vbYes Then
   If Me.Dirty = True Then
   
   If MsgBox("هل تريد الحفظ", vbYesNo, "حفظ السجل") = vbNo Then
    Me.Undo
    DoCmd.Close
   
    
     Else
      DoCmd.Save
      DoCmd.Close
       
      

  End If
  Else
   DoCmd.Close
   
   
     
  End If
   Else
 
   Me.sr1.SetFocus
   
End If
End Sub








Private Sub btnsavecat_Click()
On Error Resume Next
    Me.btnsavecat.Enabled = False
Me.anew.Enabled = True
Me.btnundocat.Enabled = False
Me.aedit.Enabled = True
Me.aeditsave.Enabled = False

Me.type.Enabled = False
Me.type.Locked = True



Me.txtid.Enabled = False
Me.txtid.Locked = True
Me.txtsanadid.Enabled = False
Me.txtsanadid.Locked = True
Me.txtdate.Enabled = False
Me.txtdate.Locked = True
Me.sandy.Enabled = False
Me.sandy.Locked = True
Me.txtcus.Enabled = False
Me.txtcus.Locked = True
Me.amount.Enabled = False
Me.amount.Locked = True
Me.type.Enabled = False
Me.type.Locked = True
Me.data.Enabled = False
Me.data.Locked = True
Me.TTSHOP.Enabled = False
Me.TTSHOP.Locked = True
Me.txtcus.Requery
DoCmd.GoToRecord , , acNewRec

End Sub

Private Sub btnundocat_Click()
On Error Resume Next
Me.Undo
Me.sr1.SetFocus
 Me.btnsavecat.Enabled = False
Me.anew.Enabled = True
Me.btnundocat.Enabled = False
Me.aedit.Enabled = True
Me.aeditsave.Enabled = False
Me.txtid.Enabled = False
Me.txtid.Locked = True
Me.txtsanadid.Enabled = False
Me.txtsanadid.Locked = True
Me.txtdate.Enabled = False
Me.txtdate.Locked = True
Me.sandy.Enabled = False
Me.sandy.Locked = True
Me.txtcus.Enabled = False
Me.txtcus.Locked = True
Me.amount.Enabled = False
Me.amount.Locked = True
Me.type.Enabled = False
Me.type.Locked = True
Me.data.Enabled = False
Me.data.Locked = True
Me.TTSHOP.Enabled = False
Me.TTSHOP.Locked = True
End Sub

Private Sub Command256_Click()
On Error Resume Next

If MsgBox("هل تريد  حذف السند ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "البيانات فارغه"
       End If
   
End Sub

Private Sub Command364_Click()
Dim folderPath As String

On Error GoTo ErrorHandler ' ????? ?????? ???????

' ?????? ?? ?? ????? Txt ????? ??? ????
If Trim(Me.txt.Value) = "" Then
    MsgBox "لم يتم العثور على مسار الملف!", vbExclamation, "خطأ"
    Exit Sub
End If

' ?????? ??? ?????? ?? ????? Txt
folderPath = Me.txt.Value

' ?????? ??? ??? ??? ?????? ???????
If Dir(folderPath, vbDirectory) <> "" Then
    ' ??? ?????? ???????? ?????? ???????
    Shell "explorer.exe " & Chr(34) & folderPath & Chr(34), vbNormalFocus
Else
    MsgBox "لم يتم العثور على مسار الملف!", vbCritical, "خطأ"
End If

Exit Sub

ErrorHandler:
MsgBox "حدث خطأ: " & Err.Description, vbCritical, "خطأ"
Err.Clear
End Sub

Private Sub Command365_Click()
Dim folderPath As String
Dim personFolder As String
Dim fileDialog As fileDialog
Dim selectedFile As String
Dim destinationPath As String
Dim fso As Object ' FileSystemObject

On Error GoTo ErrorHandler ' تفعيل معالجة الأخطاء

' إنشاء كائن FileSystemObject
Set fso = CreateObject("Scripting.FileSystemObject")

' التحقق من إدخال اسم المشروع
If Trim(Me.x2.Value) = "" Then
    MsgBox "الرجاء إدخال اسم المشروع!", vbExclamation, "تحذير"
    Exit Sub
End If

' تحديد مسار مجلد PDF_Contractors
folderPath = CurrentProject.Path & "\PDF_Supplier Paid"

' إنشاء المجلد إذا لم يكن موجودًا
If Not fso.FolderExists(folderPath) Then
    fso.CreateFolder folderPath
End If

' إنشاء مجلد باسم المشروع داخل PDF_Contractors
personFolder = folderPath & "\" & Trim(Me.x2.Value)
If Not fso.FolderExists(personFolder) Then
    fso.CreateFolder personFolder
End If

' **حفظ المسار في TextBox**
Me.txt.Value = personFolder

' فتح مربع حوار لاختيار الملف
Set fileDialog = Application.fileDialog(msoFileDialogFilePicker)
With fileDialog
    .Title = "اختر ملف PDF أو صورة"
    .Filters.Clear
    .Filters.add "ملفات PDF والصور", "*.pdf; *.jpg; *.jpeg; *.png; *.bmp; *.gif"
    .AllowMultiSelect = False
    If .Show = -1 Then
        selectedFile = .SelectedItems(1)
    Else
        Exit Sub ' إلغاء العملية إذا لم يتم الاختيار
    End If
End With

' تحديد المسار الوجهة
destinationPath = personFolder & "\" & fso.GetFileName(selectedFile)

Dim counter As Integer
counter = 1

' التحقق من عدم وجود الملف بنفس الاسم، وإضافة ترقيم إذا لزم الأمر
While fso.FileExists(destinationPath)
    destinationPath = personFolder & "\" & "نسخة_" & counter & "_" & fso.GetFileName(selectedFile)
    counter = counter + 1
Wend

' نسخ الملف إلى المجلد المحدد
fso.CopyFile selectedFile, destinationPath

' **حفظ المسار الجديد في الحقل x2**
Me.x3.Value = destinationPath

MsgBox "تم حفظ الملف بنجاح في: " & vbCrLf & destinationPath, vbInformation, "النجاح"

' تنظيف الذاكرة
Set fileDialog = Nothing
Set fso = Nothing
Exit Sub

ErrorHandler:
MsgBox "حدث خطأ: " & Err.Description, vbCritical, "الخطأ"
Err.Clear
End Sub

Private Sub Command367_Click()
Dim filepath As String

On Error GoTo ErrorHandler ' تفعيل معالجة الأخطاء

' التحقق من أن الحقل x2 يحتوي على مسار صالح
If Trim(Me.x3.Value) = "" Then
    MsgBox "لم يتم العثور على مسار الملف!", vbExclamation, "تحذير"
    Exit Sub
End If

filepath = Me.x3.Value ' الحصول على المسار من الحقل x2

' التحقق مما إذا كان الملف موجودًا
If Dir(filepath) = "" Then
    MsgBox "الملف غير موجود في المسار المحدد!", vbCritical, "خطأ"
    Exit Sub
End If

' فتح الملف باستخدام البرنامج الافتراضي
Call Shell("explorer.exe " & Chr(34) & filepath & Chr(34), vbNormalFocus)
Exit Sub

ErrorHandler:
MsgBox "حدث خطأ: " & Err.Description, vbCritical, "الخطأ"
Err.Clear
End Sub

Private Sub Command447_Click()
On Error Resume Next
DoCmd.GoToRecord , , acLast
Me.balance = DLookup("[bala]", "q-balSus", "[id]=" & [txtcus])
End Sub

Private Sub Command448_Click()
On Error Resume Next
DoCmd.GoToRecord , , acFirst
Me.balance = DLookup("[bala]", "q-balSus", "[id]=" & [txtcus])
End Sub

Private Sub Command514_Click()
On Error Resume Next
DoCmd.GoToRecord , , acPrevious
Me.balance = DLookup("[bala]", "q-balSus", "[id]=" & [txtcus])
End Sub

Private Sub Command515_Click()
On Error Resume Next
DoCmd.GoToRecord , , acNext
Me.balance = DLookup("[bala]", "q-balSus", "[id]=" & [txtcus])
End Sub

Private Sub Command530_Click()
On Error Resume Next
DoCmd.OpenReport "sanadSup", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command551_Click()
DoCmd.OpenReport "sanadSup", acViewPreview
End Sub

Private Sub data_Exit(Cancel As Integer)
On Error Resume Next
Me.txtcus.SetFocus
End Sub

Private Sub Form_BeforeUpdate(Cancel As Integer)
On Error Resume Next
If CONFR = False Then Exit Sub

End Sub
















Private Sub Form_Load()
On Error Resume Next
Me.balance = DLookup("[bala]", "q-balSus", "[id]=" & [txtcus])
End Sub

Private Sub sr1_AfterUpdate()
On Error Resume Next
DoCmd.Requery
Me.balance = DLookup("[bala]", "q-balSus", "[id]=" & [txtcus])
End Sub

Private Sub sr12_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub sr2_AfterUpdate()
On Error Resume Next
DoCmd.Requery
Me.balance = DLookup("[bala]", "q-balSus", "[id]=" & [txtcus])
End Sub

Private Sub sr3_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub sr12_Change()

End Sub

Private Sub sr4_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub sr5_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub sr5_BeforeUpdate(Cancel As Integer)

End Sub



Private Sub txtcus_AfterUpdate()

End Sub

Private Sub txtcus_DblClick(Cancel As Integer)
DoCmd.OpenForm "d4"
End Sub

Private Sub txtcus_GotFocus()
Me.txtcus.Requery
End Sub

Private Sub type_Change()
'If Me.type = "شيك" Then
'Me.check_no.Enabled = True
'Me.check_no.Locked = False
'Me.check_date.Enabled = True
'Me.check_date.Locked = False
'Else



'Me.check_no.Enabled = False
'Me.check_no.Locked = True
'Me.check_date.Enabled = False
'Me.check_date.Locked = True
'End If
End Sub

Private Sub update_Click()
On Error Resume Next
Me.txtcus.Requery
End Sub