Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = True
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = False
Option Compare Database

Private Sub btnEDIT_Click()
On Error Resume Next


 Me.btnNew.Enabled = False
Me.btnSave.Enabled = True
Me.BtnUndo.Enabled = True
Me.btnEDIT.Enabled = False
Me.z1.Enabled = True
Me.z1.Locked = False

Me.z2.Enabled = True
Me.z2.Locked = False

Me.z3.Enabled = True
Me.z3.Locked = False
Me.z4.Enabled = True
Me.z4.Locked = False
Me.z5.Enabled = True
Me.z5.Locked = False
Me.z6.Enabled = True
Me.z6.Locked = False
Me.z7.Enabled = True
Me.z7.Locked = False
Me.z8.Enabled = True
Me.z8.Locked = False
Me.z9.Enabled = True
Me.z9.Locked = False
'Me.z10.Enabled = True
'Me.z10.Locked = False
'
'
'Me.z11.Enabled = True
'Me.z11.Locked = False



End Sub

Private Sub btnnew_Click()
On Error Resume Next

 Me.btnNew.Enabled = False
Me.btnSave.Enabled = True
Me.BtnUndo.Enabled = True
Me.btnEDIT.Enabled = False
Me.z1.Enabled = True
Me.z1.Locked = False

Me.z2.Enabled = True
Me.z2.Locked = False

Me.z3.Enabled = True
Me.z3.Locked = False
Me.z4.Enabled = True
Me.z4.Locked = False
Me.z5.Enabled = True
Me.z5.Locked = False
Me.z6.Enabled = True
Me.z6.Locked = False
Me.z7.Enabled = True
Me.z7.Locked = False
Me.z8.Enabled = True
Me.z8.Locked = False
Me.z9.Enabled = True
Me.z9.Locked = False
'Me.z10.Enabled = True
'Me.z10.Locked = False
''
'Me.z11.Enabled = True
'Me.z11.Locked = False


DoCmd.GoToRecord , , acNewRec


End Sub

Private Sub btnSave_Click()
On Error GoTo ahmed:
Me.btnNew.Enabled = True
Me.btnSave.Enabled = False
Me.BtnUndo.Enabled = False
Me.btnEDIT.Enabled = True
Me.z1.Enabled = False
Me.z1.Locked = True


Me.z2.Enabled = False
Me.z2.Locked = True

Me.z3.Enabled = False
Me.z3.Locked = True
Me.z4.Enabled = False
Me.z4.Locked = True
Me.z5.Enabled = False
Me.z5.Locked = True
Me.z6.Enabled = False
Me.z6.Locked = True
Me.z7.Enabled = False
Me.z7.Locked = True
Me.z8.Enabled = False
Me.z8.Locked = True
Me.z9.Enabled = False
Me.z9.Locked = True
'Me.z10.Enabled = False
'Me.z10.Locked = True
'
'
'Me.z11.Enabled = False
'Me.z11.Locked = True





DoCmd.GoToRecord , , acNewRec

'Me.sr1.Requery
Exit Sub
ahmed:
MsgBox "هذا الموظف موجود بالفعل الرجاء التغير او الخروج"
Me.Undo
End Sub

Private Sub BtnUndo_Click()
Me.btnNew.Enabled = True
Me.btnSave.Enabled = False
Me.BtnUndo.Enabled = False
Me.btnEDIT.Enabled = True
Me.z1.Enabled = False
Me.z1.Locked = True

Me.z2.Enabled = False
Me.z2.Locked = True

Me.z3.Enabled = False
Me.z3.Locked = True
Me.z4.Enabled = False
Me.z4.Locked = True
Me.z5.Enabled = False
Me.z5.Locked = True
Me.z6.Enabled = False
Me.z6.Locked = True
Me.z7.Enabled = False
Me.z7.Locked = True
Me.z8.Enabled = False
Me.z8.Locked = True
Me.z9.Enabled = False
Me.z9.Locked = True
'Me.z10.Enabled = False
'Me.z10.Locked = True
'
'
'
'
'Me.z11.Enabled = False
'Me.z11.Locked = True



Me.Undo
End Sub

Private Sub C1_AfterUpdate()
DoCmd.Requery
End Sub

Private Sub ch3_Click()
Me.CH1 = False
Me.ch2 = False
Me.ch3 = True
End Sub

Private Sub Command176_Click()
On Error Resume Next

  If MsgBox("هل تريد  حذف العملية ", vbYesNo, "الحذف") = vbNo Then
DoCmd.CancelEvent
Else

   
       On Error GoTo handel:
        
            DoCmd.RunCommand acCmdDeleteRecord
              




  
            DoCmd.Requery
     Exit Sub
handel:
    MsgBox "تأكد من البيانات"
       End If

End Sub

Private Sub Command193_Click()
DoCmd.Requery
End Sub







Private Sub Command234_Click()
Dim fdialog As Office.fileDialog
Dim filepath As String
Set fdialog = Application.fileDialog(msoFileDialogFilePicker)
With fdialog
.Title = "select image"
.AllowMultiSelect = False
.Filters.Clear
.Filters.add "imagefile", "*.jpg;*.bmb; *.png"

        If .Show Then
        filepath = .SelectedItems(1)
        [imagepath] = filepath
        Else
        Exit Sub
        End If
  End With
End Sub




Private Sub t16_AfterUpdate()

End Sub

Private Sub t17_AfterUpdate()

End Sub

Private Sub t18_AfterUpdate()

End Sub

Private Sub t19_AfterUpdate()

End Sub

Private Sub Command300_Click()
Me.CH1 = False
Me.ch2 = True
Me.ch3 = False
End Sub

Private Sub Command301_Click()
Me.CH1 = False
Me.ch2 = False
Me.ch3 = True
End Sub

Private Sub sr1_AfterUpdate()
'DoCmd.Requery
End Sub

Private Sub sr1_Click()
Me.sr1.Requery
End Sub

Private Sub Command236_Click()
On Error Resume Next
DoCmd.OpenReport "shehada", acViewPreview
End Sub

Private Sub Command237_Click()
On Error Resume Next
DoCmd.OpenReport "shehada", acViewPreview
DoCmd.RunCommand acCmdPrint
End Sub

Private Sub Command426_Click()
DoCmd.OpenForm "FMostandat"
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
folderPath = CurrentProject.Path & "\PDF_Contractors Paid"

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

Private Sub sr2_AfterUpdate()
'DoCmd.Requery
End Sub

Private Sub Command273_Click()
DoCmd.Requery
End Sub

Private Sub Form_Timer()
'On Error Resume Next
'time.Value = Format(Now(), "HH:MM:SS AM/PM")
'Me.lblscrollinglabel.Caption = Mid(Me.lblscrollinglabel.Caption, 2, _
'(Len(Me.lblscrollinglabel.Caption) - 1)) & Left(Me.lblscrollinglabel.Caption, 1)
End Sub

Private Sub sr2_DblClick(Cancel As Integer)
DoCmd.OpenForm "d3"
End Sub

Private Sub z3_AfterUpdate()
'Me.z4 = DLookup("[Country]![code]", "[Country]", "[Country]![id]=[z3]")
End Sub

Private Sub z4_AfterUpdate()
Me.z11 = DLookup("[Cuspr]![CusName]", "[Cuspr]", "[Cuspr]![id]=[z4]")
End Sub