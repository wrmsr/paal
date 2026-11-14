.text
.balign 16
.globl ifc1
ifc1:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	bnez a2, .L2
	mv a0, t0
.L2:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifc1, @function
.size ifc1, .-ifc1
/* end function ifc1 */

.text
.balign 16
.globl ifc2
ifc2:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	xor t1, a2, 42
	snez t1, t1
	bnez t1, .L5
	mv a0, t0
.L5:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifc2, @function
.size ifc2, .-ifc2
/* end function ifc2 */

.text
.balign 16
.globl ifc3
ifc3:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	li t1, 42
	sltu t1, t1, a2
	bnez t1, .L8
	mv a0, t0
.L8:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifc3, @function
.size ifc3, .-ifc3
/* end function ifc3 */

.text
.balign 16
.globl ifclts
ifclts:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	flt.s t1, fa0, fa1
	bnez t1, .L11
	mv a0, t0
.L11:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifclts, @function
.size ifclts, .-ifclts
/* end function ifclts */

.text
.balign 16
.globl ifcles
ifcles:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	fle.s t1, fa0, fa1
	bnez t1, .L14
	mv a0, t0
.L14:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifcles, @function
.size ifcles, .-ifcles
/* end function ifcles */

.text
.balign 16
.globl ifcgts
ifcgts:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	fgt.s t1, fa0, fa1
	bnez t1, .L17
	mv a0, t0
.L17:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifcgts, @function
.size ifcgts, .-ifcgts
/* end function ifcgts */

.text
.balign 16
.globl ifcges
ifcges:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	fge.s t1, fa0, fa1
	bnez t1, .L20
	mv a0, t0
.L20:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifcges, @function
.size ifcges, .-ifcges
/* end function ifcges */

.text
.balign 16
.globl ifceqs
ifceqs:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	feq.s t1, fa0, fa1
	bnez t1, .L23
	mv a0, t0
.L23:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifceqs, @function
.size ifceqs, .-ifceqs
/* end function ifceqs */

.text
.balign 16
.globl ifcnes
ifcnes:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	feq.s t1, fa0, fa1
	xor t1, t1, 1
	bnez t1, .L26
	mv a0, t0
.L26:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifcnes, @function
.size ifcnes, .-ifcnes
/* end function ifcnes */

.text
.balign 16
.globl ifcos
ifcos:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	feq.s t2, fa1, fa1
	feq.s t1, fa0, fa0
	and t1, t1, t2
	bnez t1, .L29
	mv a0, t0
.L29:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifcos, @function
.size ifcos, .-ifcos
/* end function ifcos */

.text
.balign 16
.globl ifcuos
ifcuos:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	mv t0, a0
	mv a0, a1
	feq.s t2, fa1, fa1
	feq.s t1, fa0, fa0
	and t1, t1, t2
	xor t1, t1, 1
	bnez t1, .L32
	mv a0, t0
.L32:
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type ifcuos, @function
.size ifcuos, .-ifcuos
/* end function ifcuos */

.section .note.GNU-stack,"",@progbits
