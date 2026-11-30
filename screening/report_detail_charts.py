"""Print charts for site evidence, purchase-price comparisons and stamp duty."""
from reportlab.lib import colors
from reportlab.pdfbase.pdfmetrics import stringWidth

from .report_visuals import Chart, CHART, GREEN, MUTED, PAPER


def pounds(value):
    return f'£{value:,.0f}' if value == round(value) else f'£{value:,.2f}'


class SiteCheckChart(Chart):
    heading = 'Site checks with cited evidence'
    groups = (
        ('Flooding', (
            ('River / sea flooding', 'River / sea flood risk'),
            ('Surface-water flooding', 'Surface-water flood risk'))),
        ('Land designations', (
            ('Conservation area', 'Conservation area'),
            ('Green belt', 'Green belt'),
            ('National landscape', 'National landscape'),
            ('National park', 'National park'))),
        ('Listed-building status', (('Subject listing', 'Subject listed-building status'),)),
    )

    def __init__(self, title, facts, **style):
        self.cited = {fact['label'] for fact in facts if fact.get('source_id')}
        count = sum(key in self.cited for _,checks in self.groups for _,key in checks)
        note = f'{count} of 7 site checks have a cited source. Nearby listings do not establish the subject’s status.'
        super().__init__('site_checks',title,[],[],147,note,**style)

    def draw(self):
        self.draw_frame()
        c = self.canv
        start = 120
        step = (self.width-start-73)/4
        for row,(group,checks) in enumerate(self.groups):
            y = self.height-38-row*33
            missing = [name for name,key in checks if key not in self.cited]
            count = len(checks)-len(missing)
            self.label(9,y,group,8.5,bold=True)
            c.setStrokeColor(MUTED)
            c.setLineWidth(.45)
            for i in range(len(checks)):
                c.setFillColor(GREEN if i<count else PAPER)
                c.rect(start+i*step,y,step-3,7,fill=1,stroke=1)
            self.label(self.width-9,y,f'{count} of {len(checks)} cited',8,align='right')
            status = 'Open: '+', '.join(missing) if missing else 'All checks in this group have cited evidence.'
            self.label(9,y-12,status,7.5,color=MUTED)


class SalePriceChart(Chart):
    heading = 'Purchase price against matched sales'

    def __init__(self,title,price,ceiling,sold,**style):
        self.price = price
        self.ceiling = ceiling
        self.sales = sorted(row['amount'] for row in sold.get('matched',[]) if row.get('amount') is not None)
        values = self.sales+[v for v in (price,ceiling) if v is not None]
        self.upper = max(values,default=0)
        scale = f'Shared scale £0–{pounds(self.upper)}. ' if self.upper else ''
        note = scale+'Ceiling uses yield and cash-flow targets. Three matched sales establish a range.'
        super().__init__('sale_test',title,[],[],94,note,**style)
        self.spaceAfter = 0

    def draw(self):
        self.draw_frame()
        c = self.canv
        sale_label = 'No matches'
        if self.sales:
            sale_label = pounds(self.sales[0])
            if self.sales[-1] != self.sales[0]:
                separator = ' / ' if len(self.sales)==2 else ' – '
                sale_label += separator+pounds(self.sales[-1])
        rows = [
            ('Modelled purchase',[] if self.price is None else [self.price],
             'Unavailable' if self.price is None else pounds(self.price)),
            ('Target ceiling',[] if self.ceiling is None else [self.ceiling],
             'Unavailable' if self.ceiling is None else pounds(self.ceiling)),
            (f'Matched sales ({len(self.sales)})',self.sales,sale_label),
        ]
        start = 16+max(stringWidth(label,self.font,7.6) for label,_,_ in rows)
        end = self.width-18-max(stringWidth(text,self.font,7.6) for _,_,text in rows)
        for i,(label,values,text) in enumerate(rows):
            y = self.height-32-14*i
            self.label(9,y-2,label,7.6)
            self.label(self.width-9,y-2,text,7.6,align='right')
            if not values:
                continue
            positions = [start+(end-start)*value/(self.upper or 1) for value in values]
            c.setStrokeColor(MUTED)
            c.setLineWidth(.4)
            c.line(start,y,end,y)
            if i==2 and len(values)>=3:
                c.setStrokeColor(GREEN)
                c.setLineWidth(2)
                c.line(positions[0],y,positions[-1],y)
            c.setFillColor(self.accent if i==1 else GREEN)
            for x in positions:
                c.circle(x,y,2.6,fill=1,stroke=0)


class StampDutyChart(Chart):
    heading = 'Stamp duty by rate band'

    def __init__(self,title,sdlt,**style):
        self.bands = sdlt.get('bands') or []
        self.total = sdlt.get('total')
        self.basis = sdlt.get('basis') or 'Band breakdown unavailable'
        super().__init__('stamp_duty',title,[],[],max(90,52+12*(len(self.bands)-1)),**style)
        self.spaceAfter = 4

    def draw(self):
        self.draw_frame()
        if self.total is None or not self.bands:
            self.label(10,self.height-40,'Total unavailable' if self.total is None else 'Total '+pounds(self.total),10,bold=True)
            message = self.caption(self.basis,self.width-20)
            message.drawOn(self.canv,10,8)
            return
        taxes = [band['tax'] for band in self.bands]
        total = sum(taxes)
        palette = [GREEN,self.accent,colors.HexColor('#688475'),colors.HexColor('#a46f4b'),colors.HexColor('#a5aa84')]
        c = self.canv
        cx,cy,radius = 43,(self.height-21)/2,27
        if sum(tax>0 for tax in taxes)>1:
            angle = 90
            for i,tax in enumerate(taxes):
                if tax>0:
                    extent = 360*tax/total
                    c.setFillColor(palette[i%len(palette)])
                    c.wedge(cx-radius,cy-radius,cx+radius,cy+radius,angle,extent,fill=1,stroke=0)
                    angle += extent
            c.setFillColor(CHART)
            c.circle(cx,cy,radius*.63,fill=1,stroke=0)
            self.label(cx,cy-2,'SDLT',7.5,align='center',bold=True)
        else:
            consideration = sum(band['portion'] for band in self.bands)
            if consideration:
                self.label(cx,cy+3,f'{100*self.total/consideration:.2f}%',12,align='center',bold=True)
                self.label(cx,cy-10,'Effective rate',7.2,align='center')
        for i,band in enumerate(self.bands):
            y = self.height-34-12*i
            c.setFillColor(palette[i%len(palette)])
            c.rect(84,y,5,5,fill=1,stroke=0)
            self.label(94,y,f"{band['rate_pct']:g}% on {pounds(band['portion'])}",8)
            self.label(self.width-9,y,pounds(band['tax']),8,align='right')
        self.label(84,8,'Total purchase tax',8,bold=True)
        self.label(self.width-9,8,pounds(self.total),8,align='right',bold=True)
