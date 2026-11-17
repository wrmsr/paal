.text
.balign 16
.globl one
one:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	sd a1, 0(a0)
	sext.w t0, a1
	srlw t0, t0, 16
	zext.w t0, t0
	sext.w t0, t0
	sext.h a0, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type one, @function
.size one, .-one
/* end function one */

.text
.balign 16
.globl two
two:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	sd a1, 0(a0)
	sext.w t0, a1
	srlw t0, t0, 8
	zext.w t0, t0
	sext.w t0, t0
	sext.h t0, t0
	sext.w t1, t0
	srlw t1, t1, 8
	and t1, t1, 255
	sext.w t2, a1
	srlw t2, t2, 16
	li t3, 65280
	and t2, t2, t3
	or t1, t1, t2
	zext.w t1, t1
	sext.w t1, t1
	sext.h t1, t1
	xor a0, t0, t1
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type two, @function
.size two, .-two
/* end function two */

.text
.balign 16
.globl three
three:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	sd a1, 0(a0)
	add t1, a0, 1
	sext.w t0, a2
	sh t0, 0(t1)
	sext.w t0, a2
	srlw t0, t0, 8
	and t0, t0, 255
	sext.w t1, a1
	srlw t1, t1, 16
	li t2, 65280
	and t1, t1, t2
	or t0, t0, t1
	zext.w t0, t0
	sext.w t0, t0
	zext.h a0, t0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type three, @function
.size three, .-three
/* end function three */

.text
.balign 16
.globl four
four:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	sd a1, 0(a0)
	sext.w t0, a1
	srlw t0, t0, 8
	zext.w t0, t0
	sext.w t0, t0
	sext.h t0, t0
	add t2, a0, 4
	sext.w t1, a2
	sb t1, 0(t2)
	sext.w t1, a2
	sllw t1, t1, 16
	li t2, 16711680
	and t1, t1, t2
	srl t2, t0, 8
	sext.w t2, t2
	and t2, t2, 255
	srl t3, a1, 16
	li t4, -16711936
	sext.w t3, t3
	and t3, t3, t4
	or t2, t2, t3
	or t1, t1, t2
	zext.w t1, t1
	add a0, t0, t1
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type four, @function
.size four, .-four
/* end function four */

.section .note.GNU-stack,"",@progbits
