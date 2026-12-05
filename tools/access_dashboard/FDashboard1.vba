' =====================================================================================================
' النموذج FDashboard1 — «لوحة المؤشرات · داشبورد 1» داخل الأكسس
' منقولة من شاشة «داشبورد 1» في برنامج A-H CODE (PostgreSQL)، والمعادلات مطابقة لـ dashboard_repository.py:
'   * مدفوعات العملاء = حركات البنك غير المصروفة التي فيها العميل (UnionCus).
'   * مدفوعات المقاولين / العمّال / الموردين = حركات البنك المصروفة لهم + «قيمة الدفعة» لفواتيرهم «نقدى»
'     (HissapAgent / UnionWorker / HissapRes).
'   * إجمالي المصروفات · رصيد البنك = كشف حساب البنك UUHissapBank (المسحوبات، والإيداعات - المسحوبات حتى نهاية الفترة).
'   * صافي ربح المشاريع = شاشة «أرباح المشاريع» FMO3amil: Income - moshtriat - Exp2 - eng - HissapIn3am.
' قراءة فقط: لا يُكتب شيء في الجداول، ولا حقول جديدة. وبلا نوافذ تفاصيل عند النقر على البطاقات (طلب المستخدم).
' =====================================================================================================

Private Const CASH_TEXT As String = "نقدى"
Private Const PURCHASE_TEXT As String = "مشتريات"
Private Const REPORT_NAME As String = "RDashboard1Print"
Private Const MONTHS_SHOWN As Integer = 12

' ألوان بطاقة الربح (موجب/سالب) = ألوان البرنامج.
Private Const COLOR_PROFIT_POS As Long = 3701267     ' #137A38
Private Const COLOR_PROFIT_NEG As Long = 1776537     ' #991B1B

' منطقة الأعمدة الشهرية (بالتويب) — يكتبها مولّد النموذج.
'@@CHART_CONSTANTS@@

' ---- التقاط صورة اللوحة للطباعة وPDF ----------------------------------------------------------------
Private Type RECT_T
    Left As Long
    Top As Long
    Right As Long
    Bottom As Long
End Type

Private Type GUID_T
    Data1 As Long
    Data2 As Integer
    Data3 As Integer
    Data4(0 To 7) As Byte
End Type

Private Type PICTDESC_T
    cbSize As Long
    picType As Long
    hImage As LongPtr
    hPal As LongPtr
End Type

Private Declare PtrSafe Function GetDC Lib "user32" (ByVal hwnd As LongPtr) As LongPtr
Private Declare PtrSafe Function ReleaseDC Lib "user32" (ByVal hwnd As LongPtr, ByVal hdc As LongPtr) As Long
Private Declare PtrSafe Function GetClientRect Lib "user32" (ByVal hwnd As LongPtr, lpRect As RECT_T) As Long
Private Declare PtrSafe Function PrintWindow Lib "user32" (ByVal hwnd As LongPtr, ByVal hdcBlt As LongPtr, ByVal nFlags As Long) As Long
Private Declare PtrSafe Function CreateCompatibleDC Lib "gdi32" (ByVal hdc As LongPtr) As LongPtr
Private Declare PtrSafe Function CreateCompatibleBitmap Lib "gdi32" (ByVal hdc As LongPtr, ByVal nWidth As Long, ByVal nHeight As Long) As LongPtr
Private Declare PtrSafe Function SelectObject Lib "gdi32" (ByVal hdc As LongPtr, ByVal hObject As LongPtr) As LongPtr
Private Declare PtrSafe Function BitBlt Lib "gdi32" (ByVal hDestDC As LongPtr, ByVal x As Long, ByVal y As Long, ByVal nWidth As Long, ByVal nHeight As Long, ByVal hSrcDC As LongPtr, ByVal xSrc As Long, ByVal ySrc As Long, ByVal dwRop As Long) As Long
Private Declare PtrSafe Function DeleteDC Lib "gdi32" (ByVal hdc As LongPtr) As Long
Private Declare PtrSafe Function DeleteObject Lib "gdi32" (ByVal hObject As LongPtr) As Long
Private Declare PtrSafe Function OleCreatePictureIndirect Lib "oleaut32" (PicDesc As PICTDESC_T, RefIID As GUID_T, ByVal fPictureOwnsHandle As Long, IPic As IPicture) As Long

Private Const PW_CLIENT_FULL As Long = 3   ' PW_CLIENTONLY + PW_RENDERFULLCONTENT

' ---- حالة اللوحة ---------------------------------------------------------------------------------
Private mDb As DAO.Database
Private mD1 As Variant          ' بداية الفترة (Null = بلا حدّ)
Private mD2 As Variant          ' نهاية الفترة (Null = بلا حدّ)، وتشمل اليوم كلّه
Private mPrj As Long            ' المشروع المختار (0 = كلّ المشاريع)
Private mActiveProjects As Long ' المشاريع التي عليها حركة في الفترة

' =====================================================================================================
' الأحداث
' =====================================================================================================
Private Sub Form_Load()
    Me.fraPeriod = 1
    Me.cboProject = 0
    RefreshDashboard
    Me.cmdRefresh.SetFocus
End Sub

Private Sub fraPeriod_AfterUpdate()
    RefreshDashboard
End Sub

Private Sub txtFrom_AfterUpdate()
    Me.fraPeriod = 4
    RefreshDashboard
End Sub

Private Sub txtTo_AfterUpdate()
    Me.fraPeriod = 4
    RefreshDashboard
End Sub

Private Sub cboProject_AfterUpdate()
    If IsNull(Me.cboProject) Then Me.cboProject = 0
    RefreshDashboard
End Sub

Private Sub cmdClearProject_Click()
    Me.cboProject = 0
    RefreshDashboard
End Sub

Private Sub cmdRefresh_Click()
    RefreshDashboard
End Sub

Private Sub cmdPrint_Click()
    PrintDashboard False
End Sub

Private Sub cmdPdf_Click()
    PrintDashboard True
End Sub

Private Sub cmdClose_Click()
    DoCmd.Close acForm, Me.Name
End Sub

' =====================================================================================================
' التحميل
' =====================================================================================================
Public Sub RefreshDashboard()
    On Error GoTo Fail
    If Not ResolvePeriod() Then Exit Sub
    mPrj = Nz(Me.cboProject, 0)
    Set mDb = CurrentDb
    DoCmd.Hourglass True
    FillProfit          ' أوّلًا: منه بطاقة الربح وعدد المشاريع التي عليها حركة
    FillTiles
    FillTotals
    FillCounts
    FillMonths
    FillHeader
    DoCmd.Hourglass False
    Exit Sub
Fail:
    DoCmd.Hourglass False
    MsgBox "تعذّر تحميل لوحة المؤشرات:" & vbCrLf & Err.Description, vbExclamation, "لوحة المؤشرات"
End Sub

' الفترة: الكلّ · هذه السنة · هذا الشهر · فترة محدّدة (يقبل أحد الطرفين فارغًا).
Private Function ResolvePeriod() As Boolean
    Select Case Nz(Me.fraPeriod, 1)
        Case 2
            mD1 = DateSerial(Year(Date), 1, 1)
            mD2 = DateSerial(Year(Date), 12, 31)
        Case 3
            mD1 = DateSerial(Year(Date), Month(Date), 1)
            mD2 = DateSerial(Year(Date), Month(Date) + 1, 0)
        Case 4
            mD1 = IIf(IsNull(Me.txtFrom), Null, Int(CDate(Nz(Me.txtFrom, 0))))
            mD2 = IIf(IsNull(Me.txtTo), Null, Int(CDate(Nz(Me.txtTo, 0))))
            If Not IsNull(mD1) And Not IsNull(mD2) Then
                If mD1 > mD2 Then
                    MsgBox "تاريخ «من» بعد تاريخ «إلى».", vbExclamation, "لوحة المؤشرات"
                    ResolvePeriod = False
                    Exit Function
                End If
            End If
        Case Else
            mD1 = Null
            mD2 = Null
    End Select
    If Nz(Me.fraPeriod, 1) <> 4 Then
        Me.txtFrom = mD1
        Me.txtTo = mD2
    End If
    ResolvePeriod = True
End Function

' =====================================================================================================
' أدوات SQL
' =====================================================================================================
Private Function SqlDate(ByVal d As Date) As String
    SqlDate = "#" & Format(d, "mm\/dd\/yyyy") & "#"
End Function

' شرط الفترة على عمود تاريخ («إلى» يشمل اليوم كلّه).
Private Function PSql(ByVal col As String) As String
    Dim s As String
    If Not IsNull(mD1) Then s = " AND " & col & ">=" & SqlDate(mD1)
    If Not IsNull(mD2) Then s = s & " AND " & col & "<" & SqlDate(DateAdd("d", 1, mD2))
    PSql = s
End Function

' كلّ الحركات حتى نهاية الفترة (رصيد البنك): بلا حدّ أدنى، والتاريخ الفارغ يدخل.
Private Function UpToSql(ByVal col As String) As String
    If Not IsNull(mD2) Then UpToSql = " AND (" & col & " Is Null OR " & col & "<" & SqlDate(DateAdd("d", 1, mD2)) & ")"
End Function

' شرط المشروع («0» = سطر بلا مشروع، فلا يدخل أيّ مشروع — كتصفية كشوف الأكسس بالمشروع).
Private Function PrjSql(ByVal expr As String) As String
    If mPrj <> 0 Then PrjSql = " AND Nz(" & expr & ",0)=" & mPrj
End Function

' يجمع أوّل عمودين (المبلغ والعدد) من استعلام تجميعي.
Private Sub Agg(ByVal sql As String, ByRef total As Double, ByRef cnt As Long)
    Dim rs As DAO.Recordset
    Set rs = mDb.OpenRecordset(sql, dbOpenSnapshot)
    total = total + Nz(rs.Fields(0).Value, 0)
    If rs.Fields.Count > 1 Then cnt = cnt + Nz(rs.Fields(1).Value, 0)
    rs.Close
End Sub

Private Function ScalarOf(ByVal sql As String) As Double
    Dim rs As DAO.Recordset
    Set rs = mDb.OpenRecordset(sql, dbOpenSnapshot)
    ScalarOf = Nz(rs.Fields(0).Value, 0)
    rs.Close
End Function

' رقم البطاقة: بفواصل ودون كسور، والسالب بعلامة الطرح (ChrW 8722) في أوّله.
Private Function FmtInt(ByVal v As Variant) As String
    Dim n As Double
    n = Round(Nz(v, 0), 0)
    If n < 0 Then
        FmtInt = ChrW(8722) & Format(Abs(n), "#,##0")
    Else
        FmtInt = Format(n, "#,##0")
    End If
End Function

Private Function Plural(ByVal n As Long, ByVal word As String) As String
    Plural = Format(n, "#,##0") & " " & word
End Function

Private Function DateText(ByVal d As Variant) As String
    DateText = Format(d, "dd\/mm\/yyyy")
End Function

' =====================================================================================================
' البطاقات الثماني
' =====================================================================================================
Private Sub SetTile(ByVal i As Integer, ByVal v As Double, ByVal subText As String)
    Me.Controls("lblVal" & i).Caption = FmtInt(v)
    Me.Controls("lblSub" & i).Caption = subText
End Sub

Private Sub FillTiles()
    Dim v As Double, n As Long
    Dim bt As String, bp As String
    bt = PSql("Data123") & PrjSql("NProj")

    ' 1) مدفوعات العملاء (UnionCus)
    v = 0: n = 0
    Agg "SELECT Sum(Amount), Count(*) FROM TbFinansial WHERE cusName2>0 AND Masrofat=False" & bt, v, n
    SetTile 1, v, Plural(n, "دفعة")

    ' 2) مدفوعات المقاولين (HissapAgent): البنك + الدفعات النقدية مع العقود (مشروعها 0)
    v = 0: n = 0
    Agg "SELECT Sum(Amount), Count(*) FROM TbFinansial WHERE NEng>0 AND Masrofat=True" & bt, v, n
    Agg "SELECT Sum(AmountPaid), Count(*) FROM sallesHead WHERE AGE_id>0 AND op_type1='" & CASH_TEXT & "'" _
        & PSql("inv_date") & PrjSql("0"), v, n
    SetTile 2, v, Plural(n, "دفعة")

    ' 3) مدفوعات العمّال (UnionWorker): البنك + الدفعات النقدية مع حساب العمّال (مشروعها 0)
    v = 0: n = 0
    Agg "SELECT Sum(Amount), Count(*) FROM TbFinansial WHERE N3amelHis>0 AND Masrofat=True" & bt, v, n
    Agg "SELECT Sum(AmountPaid), Count(*) FROM [3amelHead] WHERE Worker_Id>0 AND op_type1='" & CASH_TEXT & "'" _
        & PSql("inv_date") & PrjSql("0"), v, n
    SetTile 3, v, Plural(n, "دفعة")

    ' 4) مدفوعات الموردين (HissapRes): البنك + فواتير «مشتريات» «نقدى» بمشروع رأسها
    v = 0: n = 0
    Agg "SELECT Sum(Amount), Count(*) FROM TbFinansial WHERE Nsupplier>0 AND Masrofat=True" & bt, v, n
    Agg "SELECT Sum(AmountPaid), Count(*) FROM purchaseHead WHERE res_id>0 AND op_type='" & PURCHASE_TEXT _
        & "' AND op_type1='" & CASH_TEXT & "'" & PSql("inv_date") & PrjSql("TypeShop"), v, n
    SetTile 4, v, Plural(n, "دفعة")

    ' 5) إجمالي المصروفات = كلّ المسحوبات في كشف البنك (UUHissapBank)
    Dim outBank As Double, outPur As Double, outWrk As Double, outCon As Double, wdN As Long
    Agg "SELECT Sum(Amount), Count(*) FROM TbFinansial WHERE Masrofat=True" & bt, outBank, wdN
    Agg "SELECT Sum(AmountPaid), Count(*) FROM purchaseHead WHERE op_type1='" & CASH_TEXT & "'" _
        & PSql("inv_date") & PrjSql("TypeShop"), outPur, wdN
    Agg "SELECT Sum(AmountPaid), Count(*) FROM [3amelHead] WHERE op_type1='" & CASH_TEXT & "'" _
        & PSql("inv_date") & PrjSql("0"), outWrk, wdN
    Agg "SELECT Sum(AmountPaid), Count(*) FROM sallesHead WHERE op_type1='" & CASH_TEXT & "'" _
        & PSql("inv_date") & PrjSql("0"), outCon, wdN
    v = outBank + outPur + outWrk + outCon
    SetTile 5, v, Plural(wdN, "حركة صرف")
    Dim tip As String
    tip = "إجمالي المصروفات = كلّ المسحوبات في كشف حساب البنك:" & vbCrLf _
        & "مصروفات من البنك (شيكات وتحويلات): " & FmtInt(outBank) & vbCrLf _
        & "دفعات نقدية مع عقود المقاولين: " & FmtInt(outCon) & vbCrLf _
        & "دفعات نقدية مع حساب العمّال: " & FmtInt(outWrk) & vbCrLf _
        & "دفعات نقدية مع فواتير المشتريات: " & FmtInt(outPur) & vbCrLf _
        & "الإجمالي: " & FmtInt(v) & " في " & Format(wdN, "#,##0") & " حركة"
    Me.lblVal5.ControlTipText = tip
    Me.lblSub5.ControlTipText = tip
    Me.lblTitle5.ControlTipText = tip

    ' 6) رصيد البنك = الإيداعات - المسحوبات حتى نهاية الفترة (كآخر سطر في كشف البنك)
    Dim bal As Double, dummy As Long, x As Double
    Dim bu As String
    bu = UpToSql("Data123") & PrjSql("NProj")
    x = 0: Agg "SELECT Sum(CASHAwel) FROM TCACHAW1 WHERE CASHAwel>0" & UpToSql("date123") & PrjSql("0"), x, dummy
    bal = x
    x = 0: Agg "SELECT Sum(Amount) FROM TbFinansial WHERE Masrofat=False" & bu, x, dummy
    bal = bal + x
    x = 0: Agg "SELECT Sum(Amount) FROM TbFinansial WHERE Masrofat=True" & bu, x, dummy
    bal = bal - x
    x = 0: Agg "SELECT Sum(AmountPaid) FROM purchaseHead WHERE op_type1='" & CASH_TEXT & "'" _
        & UpToSql("inv_date") & PrjSql("TypeShop"), x, dummy
    bal = bal - x
    x = 0: Agg "SELECT Sum(AmountPaid) FROM [3amelHead] WHERE op_type1='" & CASH_TEXT & "'" _
        & UpToSql("inv_date") & PrjSql("0"), x, dummy
    bal = bal - x
    x = 0: Agg "SELECT Sum(AmountPaid) FROM sallesHead WHERE op_type1='" & CASH_TEXT & "'" _
        & UpToSql("inv_date") & PrjSql("0"), x, dummy
    bal = bal - x
    bp = IIf(mPrj <> 0, "للمشروع · ", "")
    If IsNull(mD2) Then
        SetTile 6, bal, bp & "الإيداعات " & ChrW(8722) & " المسحوبات"
    Else
        SetTile 6, bal, bp & "حتى " & DateText(mD2)
    End If

    ' 8) سندات الصرف (الإيصال) — لا مشروع لها
    v = 0: n = 0
    Agg "SELECT Sum(Amount), Count(*) FROM tbSanad WHERE True" & PSql("Date123"), v, n
    SetTile 8, v, Plural(n, "سندًا") & IIf(mPrj <> 0, " · كلّ المشاريع (السند بلا مشروع)", "")
End Sub

' =====================================================================================================
' أرباح المشاريع (FMO3amil) — الجدول وبطاقة صافي الربح
' =====================================================================================================
Private Function ProfitSql(ByVal activeOnly As Boolean) As String
    Dim bt As String, hd As String, s As String, safi As String, lines As String, w As String
    bt = PSql("Data123")
    hd = PSql("inv_date")
    safi = "(Nz(r1.s,0)-Nz(s1.s,0)-Nz(s2.s,0)-Nz(s3.s,0)-Nz(s4.s,0))"
    lines = "(Nz(r1.n,0)+Nz(s1.n,0)+Nz(s2.n,0)+Nz(s3.n,0)+Nz(s4.n,0))"
    s = "SELECT p.id, p.NumberPices, p.NameProj, c.CustomerN, CDbl(Nz(r1.s,0)) AS r1v, CDbl(Nz(s1.s,0)) AS s1v, " _
      & "CDbl(Nz(s2.s,0)) AS s2v, CDbl(Nz(s3.s,0)) AS s3v, CDbl(Nz(s4.s,0)) AS s4v, " & safi & " AS safi, " & lines & " AS linesN " _
      & "FROM ((((([tb-Shopes] AS p LEFT JOIN TCustomer AS c ON p.CusName = c.id) " _
      & "LEFT JOIN (SELECT NProj AS pj, Sum(Amount) AS s, Count(*) AS n FROM Income WHERE True" & bt _
      & " GROUP BY NProj) AS r1 ON p.id = r1.pj) " _
      & "LEFT JOIN (SELECT ProjectName AS pj, Sum(total) AS s, Count(*) AS n FROM moshtriat WHERE True" & hd _
      & " GROUP BY ProjectName) AS s1 ON p.id = s1.pj) " _
      & "LEFT JOIN (SELECT NProj AS pj, Sum(Amount) AS s, Count(*) AS n FROM Exp2 WHERE True" & bt _
      & " GROUP BY NProj) AS s2 ON p.id = s2.pj) " _
      & "LEFT JOIN (SELECT ProjectName AS pj, Sum(total) AS s, Count(*) AS n FROM eng WHERE True" & hd _
      & " GROUP BY ProjectName) AS s3 ON p.id = s3.pj) " _
      & "LEFT JOIN (SELECT ProjectName AS pj, Sum(total) AS s, Count(*) AS n FROM HissapIn3am WHERE True" & hd _
      & " GROUP BY ProjectName) AS s4 ON p.id = s4.pj"
    w = " WHERE True"
    If mPrj <> 0 Then w = w & " AND p.id=" & mPrj
    If activeOnly Then w = w & " AND " & lines & ">0"
    ProfitSql = s & w & " ORDER BY " & safi & " DESC, p.NumberPices, p.id"
End Function

Private Sub FillProfit()
    Dim rs As DAO.Recordset, total As Double, safi As Double
    Dim winners As Long, losers As Long, even As Long, idle As Long
    Set rs = mDb.OpenRecordset(ProfitSql(False), dbOpenSnapshot)
    Do While Not rs.EOF
        safi = Round(Nz(rs!safi, 0), 2)
        total = total + safi
        If Nz(rs!linesN, 0) > 0 Then
            If safi > 0 Then
                winners = winners + 1
            ElseIf safi < 0 Then
                losers = losers + 1
            Else
                even = even + 1
            End If
        Else
            idle = idle + 1
        End If
        rs.MoveNext
    Loop
    rs.Close
    mActiveProjects = winners + losers + even

    Dim subText As String
    If mPrj <> 0 Then
        If total > 0 Then
            subText = "رابح"
        ElseIf total < 0 Then
            subText = "خاسر"
        ElseIf mActiveProjects > 0 Then
            subText = "بلا ربح"
        Else
            subText = "بلا حركة"
        End If
    Else
        subText = winners & " رابح · " & losers & " خاسر"
        If even > 0 Then subText = subText & " · " & even & " متعادل"
        subText = subText & " · " & idle & " بلا حركة"
    End If
    SetTile 7, total, subText
    Me.boxTile7.BackColor = IIf(total >= 0, COLOR_PROFIT_POS, COLOR_PROFIT_NEG)

    Me.subProfit.Form.RecordSource = ProfitSql(True)
    Me.lblProfitHint.Caption = Format(mActiveProjects, "#,##0") & " مشروعًا عليها حركة"
End Sub

' =====================================================================================================
' الإجماليات الأربعة: المشتريات · عقود المقاولين · حساب العمّال · الأعمال الإضافية
' =====================================================================================================
Private Sub SetTotal(ByVal i As Integer, ByVal v As Double, ByVal subText As String)
    Me.Controls("lblTotVal" & i).Caption = FmtInt(v)
    Me.Controls("lblTotSub" & i).Caption = subText
End Sub

Private Sub DocTotal(ByVal i As Integer, ByVal head As String, ByVal lines As String, ByVal unit As String)
    Dim w As String, v As Double, n As Long, dummy As Long
    w = " FROM " & head & " AS h INNER JOIN " & lines & " AS l ON h.id = l.inv_id WHERE True" _
        & PSql("h.inv_date") & PrjSql("l.ProjectName")
    Agg "SELECT Sum(l.total)" & w, v, dummy
    n = ScalarOf("SELECT Count(*) FROM (SELECT DISTINCT h.id" & w & ") AS q")
    SetTotal i, v, Plural(n, unit)
End Sub

Private Sub FillTotals()
    DocTotal 1, "purchaseHead", "purchaseData", "فاتورة"
    DocTotal 2, "sallesHead", "Sallesdata", "عقدًا"
    DocTotal 3, "[3amelHead]", "[3ameldata]", "حركة"
    Dim v As Double, n As Long
    Agg "SELECT Sum(Amunt), Count(*) FROM CustomerAdd WHERE True" & PSql("Date123") & PrjSql("Proj1"), v, n
    SetTotal 4, v, Plural(n, "عملًا")
End Sub

' =====================================================================================================
' الأعداد الخمسة (لا تتأثّر بالفترة ولا بالمشروع)
' =====================================================================================================
Private Sub SetCount(ByVal i As Integer, ByVal v As Long, ByVal subText As String)
    Me.Controls("lblCntVal" & i).Caption = Format(v, "#,##0")
    Me.Controls("lblCntSub" & i).Caption = subText
End Sub

Private Sub FillCounts()
    SetCount 1, DCount("*", "TCustomer"), "لهم " & Format(ScalarOf( _
        "SELECT Count(*) FROM [tb-Shopes] AS p WHERE p.CusName IN (SELECT id FROM TCustomer)"), "#,##0") & " مشروعًا"
    SetCount 2, DCount("*", "[tb-Shopes]"), Format(DCount("*", "ProgData"), "#,##0") & " وحدة · " _
        & Format(mActiveProjects, "#,##0") & " عليها حركة"
    SetCount 3, DCount("*", "TbAgent"), Plural(DCount("*", "sallesHead"), "عقدًا")
    SetCount 4, DCount("*", "supplier"), Plural(DCount("*", "purchaseHead"), "فاتورة شراء")
    SetCount 5, DCount("*", "TbWORKER"), Plural(DCount("*", "[3amelHead]"), "حركة حساب")
End Sub

' =====================================================================================================
' الإيداعات والمسحوبات لكلّ شهر (آخر 12 شهرًا فيها حركة في الفترة، دون رصيد أوّل المدّة)
' =====================================================================================================
Private Sub AddMonths(ByVal d As Object, ByVal tbl As String, ByVal dateCol As String, ByVal valCol As String, _
                      ByVal cond As String, ByVal prjExpr As String, ByVal idx As Integer)
    Dim rs As DAO.Recordset, key As String, arr As Variant, m As String
    m = "Format(" & dateCol & ",'yyyy-mm')"
    Set rs = mDb.OpenRecordset("SELECT " & m & " AS mk, Sum(" & valCol & ") AS v FROM " & tbl _
        & " WHERE " & dateCol & " Is Not Null" & cond & PSql(dateCol) & PrjSql(prjExpr) & " GROUP BY " & m, dbOpenSnapshot)
    Do While Not rs.EOF
        key = rs!mk
        If Not d.Exists(key) Then d.Add key, Array(0#, 0#)
        arr = d(key)
        arr(idx) = arr(idx) + Nz(rs!v, 0)
        d(key) = arr
        rs.MoveNext
    Loop
    rs.Close
End Sub

Private Sub FillMonths()
    Dim d As Object
    Set d = CreateObject("Scripting.Dictionary")
    AddMonths d, "TbFinansial", "Data123", "Amount", " AND Masrofat=False", "NProj", 0
    AddMonths d, "TbFinansial", "Data123", "Amount", " AND Masrofat=True", "NProj", 1
    AddMonths d, "purchaseHead", "inv_date", "AmountPaid", " AND op_type1='" & CASH_TEXT & "'", "TypeShop", 1
    AddMonths d, "[3amelHead]", "inv_date", "AmountPaid", " AND op_type1='" & CASH_TEXT & "'", "0", 1
    AddMonths d, "sallesHead", "inv_date", "AmountPaid", " AND op_type1='" & CASH_TEXT & "'", "0", 1

    Dim mk() As String, n As Long, i As Long, j As Long, tmp As String, k As Variant
    n = d.Count
    If n > 0 Then
        ReDim mk(0 To n - 1)
        i = 0
        For Each k In d.Keys
            mk(i) = k
            i = i + 1
        Next
        For i = 1 To n - 1                       ' ترتيب الأشهر تصاعديًّا
            tmp = mk(i)
            j = i - 1
            Do While j >= 0
                If mk(j) <= tmp Then Exit Do
                mk(j + 1) = mk(j)
                j = j - 1
            Loop
            mk(j + 1) = tmp
        Next
    End If

    Dim first As Long, shown As Long, maxV As Double, arr As Variant
    first = IIf(n > MONTHS_SHOWN, n - MONTHS_SHOWN, 0)
    shown = n - first
    For i = first To n - 1
        arr = d(mk(i))
        If arr(0) > maxV Then maxV = arr(0)
        If arr(1) > maxV Then maxV = arr(1)
    Next

    Dim names As Variant
    names = Array("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", _
                  "أكتوبر", "نوفمبر", "ديسمبر")
    Dim slotW As Double, slotRight As Double, bw As Long, center As Double, tip As String, title As String
    If shown > 0 Then slotW = (CH_RIGHT - CH_LEFT) / shown
    bw = IIf(slotW * 0.3 > 330, 330, slotW * 0.3)
    For i = 0 To MONTHS_SHOWN - 1
        If i < shown Then
            arr = d(mk(first + i))
            slotRight = CH_RIGHT - i * slotW              ' أوّل الأشهر يمينًا
            center = slotRight - slotW / 2
            title = names(CInt(Mid(mk(first + i), 6, 2)) - 1) & " " & Left(mk(first + i), 4)
            tip = title & vbCrLf & "الإيداعات: " & FmtInt(arr(0)) & vbCrLf & "المسحوبات: " & FmtInt(arr(1))
            PlaceBar Me.Controls("lblBarD" & i), center + 15, bw, arr(0), maxV, tip
            PlaceBar Me.Controls("lblBarW" & i), center - 15 - bw, bw, arr(1), maxV, tip
            With Me.Controls("lblMon" & i)
                .Left = slotRight - slotW - 90       ' أعرض قليلًا من الخانة حتى لا يُقصّ اسم الشهر
                .Width = slotW + 180
                .Caption = names(CInt(Mid(mk(first + i), 6, 2)) - 1)
                .ControlTipText = tip
                .Visible = True
            End With
        Else
            Me.Controls("lblBarD" & i).Visible = False
            Me.Controls("lblBarW" & i).Visible = False
            Me.Controls("lblMon" & i).Visible = False
        End If
    Next

    If shown = 0 Then
        Me.lblBarsHint.Caption = "لا حركات في الفترة"
    ElseIf Left(mk(first), 4) = Left(mk(n - 1), 4) Then
        Me.lblBarsHint.Caption = Left(mk(first), 4)
    Else
        Me.lblBarsHint.Caption = Left(mk(first), 4) & " – " & Left(mk(n - 1), 4)
    End If
End Sub

Private Sub PlaceBar(ByVal ctl As Control, ByVal x As Long, ByVal w As Long, ByVal v As Double, _
                     ByVal maxV As Double, ByVal tip As String)
    Dim h As Long
    If v <= 0 Or maxV <= 0 Then
        ctl.Visible = False
        Exit Sub
    End If
    h = (v / maxV) * (CH_BASE - CH_TOP)
    If h < 30 Then h = 30
    ctl.Visible = False
    ctl.Height = h
    ctl.Top = CH_BASE - h
    ctl.Left = x
    ctl.Width = w
    ctl.ControlTipText = tip
    ctl.Visible = True
End Sub

' =====================================================================================================
' الشريط العلوي: المستخدم والوقت
' =====================================================================================================
Private Sub FillHeader()
    Dim hh As Integer, u As String
    hh = Hour(Now) Mod 12
    If hh = 0 Then hh = 12
    Me.lblClock.Caption = Format(Date, "dd\/mm\/yyyy") & "   " & hh & ":" & Format(Minute(Now), "00") _
        & IIf(Hour(Now) < 12, " ص", " م")
    On Error Resume Next
    If CurrentProject.AllForms("Main").IsLoaded Then u = Nz(Forms("Main")!Txt1, "")
    On Error GoTo 0
    Me.lblUser.Caption = "المستخدم: " & u
    Me.lblUser.Visible = (u <> "")
End Sub

' =====================================================================================================
' الطباعة وPDF = صورة اللوحة كما هي (أفقي)، كما في البرنامج
' =====================================================================================================
Private Sub PrintDashboard(ByVal asPdf As Boolean)
    Dim shot As String, target As String
    On Error GoTo Fail
    shot = Environ$("TEMP") & "\FDashboard1_print.bmp"
    If Not SaveShot(shot) Then
        MsgBox "تعذّر التقاط صورة اللوحة.", vbExclamation, "لوحة المؤشرات"
        Exit Sub
    End If
    TempVars.Add "DashShot", shot
    If asPdf Then
        target = AskPdfPath()
        If target = "" Then Exit Sub
        DoCmd.OutputTo acOutputReport, REPORT_NAME, acFormatPDF, target, True
    Else
        DoCmd.OpenReport REPORT_NAME, acViewPreview
        On Error Resume Next
        DoCmd.RunCommand acCmdPrint
        DoCmd.Close acReport, REPORT_NAME
    End If
    Exit Sub
Fail:
    If Err.Number <> 2501 Then MsgBox "تعذّرت الطباعة:" & vbCrLf & Err.Description, vbExclamation, "لوحة المؤشرات"
End Sub

Private Function AskPdfPath() As String
    Dim fd As Object, s As String
    Set fd = Application.FileDialog(2)       ' msoFileDialogSaveAs
    fd.Title = "حفظ لوحة المؤشرات PDF"
    fd.InitialFileName = CurrentProject.Path & "\لوحة المؤشرات - داشبورد 1 - " & Format(Date, "yyyy-mm-dd") & ".pdf"
    If fd.Show = -1 Then
        s = fd.SelectedItems(1)
        If LCase(Right(s, 4)) <> ".pdf" Then s = s & ".pdf"
    End If
    AskPdfPath = s
End Function

' يحفظ صورة محتوى النموذج (BMP) — PrintWindow ثمّ نسخ الشاشة إن فشل.
Public Function SaveShot(ByVal path As String) As Boolean
    Dim rc As RECT_T, hScr As LongPtr, hMem As LongPtr, hBmp As LongPtr, hOld As LongPtr
    Dim w As Long, h As Long, pd As PICTDESC_T, iid As GUID_T, pic As IPicture, ok As Long
    Me.Repaint
    DoEvents
    GetClientRect Me.hwnd, rc
    w = rc.Right - rc.Left
    h = rc.Bottom - rc.Top
    If w <= 0 Or h <= 0 Then Exit Function
    hScr = GetDC(0)
    hMem = CreateCompatibleDC(hScr)
    hBmp = CreateCompatibleBitmap(hScr, w, h)
    hOld = SelectObject(hMem, hBmp)
    ok = PrintWindow(Me.hwnd, hMem, PW_CLIENT_FULL)
    If ok = 0 Then
        Dim hWin As LongPtr
        hWin = GetDC(Me.hwnd)
        BitBlt hMem, 0, 0, w, h, hWin, 0, 0, &HCC0020
        ReleaseDC Me.hwnd, hWin
    End If
    SelectObject hMem, hOld
    DeleteDC hMem
    ReleaseDC 0, hScr
    pd.cbSize = LenB(pd)
    pd.picType = 1                            ' PICTYPE_BITMAP
    pd.hImage = hBmp
    iid.Data1 = &H7BF80980                    ' IID_IPicture {7BF80980-BF32-101A-8BBB-00AA00300CAB}
    iid.Data2 = &HBF32
    iid.Data3 = &H101A
    iid.Data4(0) = &H8B: iid.Data4(1) = &HBB: iid.Data4(2) = &H0: iid.Data4(3) = &HAA
    iid.Data4(4) = &H0: iid.Data4(5) = &H30: iid.Data4(6) = &HC: iid.Data4(7) = &HAB
    If OleCreatePictureIndirect(pd, iid, 1, pic) = 0 Then
        If Dir(path) <> "" Then Kill path
        stdole.SavePicture pic, path
        SaveShot = (Dir(path) <> "")
    Else
        DeleteObject hBmp
    End If
End Function
